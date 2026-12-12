"""Separate replay requiring identification of the complete menu verdict.

Inputs are only the rounded gate summaries. The lower bound and the sealed
reference are read after both orders stop. This experiment adds no raw data.
"""

import argparse
from pathlib import Path
from statistics import mean

from .benchmark import acquire, inputs, train
from .completion import minimum, polarity_order, run
from .core import Spec, assess, bounds
from .sources import save, write_csv
from .spice import simulate
from .tiles import TILE
from .witness import representative


def evaluate(out, spice=False, data=Path("data"), tracks=("etest", "mpw", "uta")):
    out.mkdir(parents=True, exist_ok=True)
    logs, certificates, totals, sims = [], [], [], []
    for track in tracks:
        if track not in ("etest", "mpw", "uta"):
            raise ValueError("unknown cohort")
        spec = Spec() if track == "uta" else TILE
        cases, labels = inputs(data if track == "uta" else data / "nist", track)
        for uid, case in cases.items():
            pool, _ = train(cases, case, spec)
            col = case["columns"]
            trials = {
                "screened": run(spec, col.__getitem__, pool),
                "polarity": run(
                    spec, col.__getitem__, first=polarity_order(spec, case["polarity"])
                ),
            }
            # A full-menu decision or a proof of its impossibility is required.
            # Neither a budget refusal nor a misspecified transcript qualifies.
            full = bounds(spec, col)
            cost, subset, alts = minimum(spec, col)
            certificates.append(
                dict(
                    track=track,
                    id=uid,
                    status=full.status,
                    min_sweeps=cost,
                    subset_mv=subset,
                    cheaper_alternatives=alts,
                )
            )
            _, old, _ = acquire(spec, case, pool, "decision")
            base = [step["drain_mv"] for step in old]
            for method, (state, steps, seen) in trials.items():
                if state.box.status != full.status or cost > len(steps):
                    raise RuntimeError(f"verdict or lower-bound violation on {uid}")
                if full.status == "ambiguous" and not state.exhausted:
                    raise RuntimeError("unsound refusal")
                score = assess(spec, state.box, labels[uid]["reference_ua"])
                same = list(seen) == base
                logs.append(
                    dict(
                        track=track,
                        id=uid,
                        method=method,
                        steps=steps,
                        status=state.box.status,
                        lower_bound=cost,
                        lo=state.box.lo,
                        hi=state.box.hi,
                        proved_full_menu_refusal=state.exhausted,
                        same_as_original_path=same,
                        cost=len(steps),
                        measured_seconds=None,
                        points=case["points_per_sweep"] * len(steps),
                        **score,
                    )
                )
                # The NIST benchmarks already test the original trajectories.
                # Simulate changed paths and the additional 77 K orders.
                if spice and (track == "uta" or not same):
                    op = simulate(spec, representative(spec, seen), case["polarity"])
                    if not score["refused"] and op["load_choice"] != state.box.status:
                        raise RuntimeError("model/decision disagreement")
                    sims.append(dict(track=track, id=uid, method=method, **op))
        for method in ("screened", "polarity"):
            group = [r for r in logs if r["track"] == track and r["method"] == method]
            calls = [r for r in group if not r["refused"]]
            refused = [r for r in group if r["refused"]]
            totals.append(
                dict(
                    track=track,
                    method=method,
                    n=len(group),
                    decided=len(calls),
                    wrong=sum(r["wrong"] for r in calls),
                    refused=len(refused),
                    refusal_rate=len(refused) / len(group),
                    mean_regret_decided=mean(r["regret"] for r in calls) if calls else None,
                    mean_loss=mean(r["loss"] for r in group),
                    covered=sum(r["covered"] for r in group),
                    sweeps=sum(r["cost"] for r in group),
                    points=sum(r["points"] for r in group),
                    sweeps_on_decisions=sum(r["cost"] for r in calls),
                    sweeps_on_refusals=sum(r["cost"] for r in refused),
                    lower_bound=sum(r["lower_bound"] for r in group),
                    at_lower_bound=sum(r["cost"] == r["lower_bound"] for r in group),
                    same_as_original_path=sum(r["same_as_original_path"] for r in group),
                )
            )
    save(out / "replays.json", logs)
    save(out / "certificates.json", certificates)
    save(out / "summary.json", totals)
    write_csv(out / "summary.csv", totals)
    if spice:
        save(out / "simulations.json", sims)
    print((out / "summary.csv").read_text())
    print(len(sims), "supplementary simulations performed in this run")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(".work/identification"))
    p.add_argument("--spice", action="store_true")
    opt = p.parse_args()
    evaluate(opt.out, opt.spice)
