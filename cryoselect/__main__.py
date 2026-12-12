"""CLI for offline replays, raw inventories and checks."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from .benchmark import acquire, benchmark, export, inputs, load_cases, sensitivity, train
from .core import Spec, bounds
from .policy import METHODS, next_sweep
from .sources import fetch_nist, fetch_uta, inventory_uta, save
from .spice import card
from .witness import examples, prove


def emit(value):
    print(json.dumps(value, indent=2, sort_keys=True, allow_nan=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest="cmd", required=True)
    fetch = actions.add_parser("fetch", help="download and verify public inputs")
    fetch.add_argument("source", choices=("nist", "uta"))
    fetch.add_argument("folder", type=Path)
    inv = actions.add_parser("inventory", help="verify raw data and rebuild summaries")
    inv.add_argument("source", choices=("nist", "uta"))
    inv.add_argument("folder", type=Path)
    inv.add_argument("--out", type=Path, default=Path(".work/data"))
    check = actions.add_parser("witness", help="construct competing fits and dense refusals")
    check.add_argument("--out", type=Path, default=Path(".work/cards"))
    check.add_argument("--spice", action="store_true")
    actions.add_parser("bound", help="exhaust the three-bit hard instance")
    plan = actions.add_parser(
        "plan", help="read a custom specification and acquired columns on stdin"
    )
    plan.add_argument(
        "--method", choices=("decision", "grid", "direct", "uncertainty"), default="decision"
    )
    case = actions.add_parser("replay", help="acquire from a single 77 K record")
    case.add_argument("id")
    case.add_argument("--method", choices=METHODS, default="decision")
    case.add_argument("--budget", type=int, default=6)
    case.add_argument("--target", type=float, default=100.0)
    case.add_argument("--card", type=Path)
    test = actions.add_parser("benchmark", help="geometry-held-out replay at 77 K")
    test.add_argument("--out", type=Path, default=Path(".work/uta"))
    test.add_argument("--spice", action="store_true")
    test.add_argument("--raw", type=Path, help="also score all points of sealed output curves")
    test.add_argument("--sensitivity", action="store_true")
    args = p.parse_args()
    folder = Path("data")
    lock = folder / "uta_blobs.txt"
    if args.cmd == "fetch":
        if args.source == "nist":
            fetch_nist(args.folder)
        else:
            fetch_uta(args.folder, lock)
    elif args.cmd == "inventory":
        if args.source == "uta":
            inventory_uta(args.folder, lock, args.out)
        else:
            from .nist import inventory_nist

            inventory_nist(args.folder, args.out)
    elif args.cmd == "bound":
        emit(prove())
    elif args.cmd == "plan":
        job = json.load(sys.stdin)
        spec = Spec.load(job["spec"])
        seen = {int(k): v for k, v in job["seen"].items()}
        if any(str(d) not in job["seen"] for d in seen) or len(seen) != len(job["seen"]):
            raise ValueError("expected distinct canonical mV keys")
        if set(seen) - set(spec.menu):
            raise ValueError("acquired bias is not in the menu")
        b = bounds(spec, seen)
        budget = job.get("budget", len(spec.menu))
        if type(budget) is not int or not len(seen) <= budget <= len(spec.menu):
            raise ValueError("invalid budget")
        action = None
        if b.status == "ambiguous" and len(seen) < budget:
            action = next_sweep(args.method, spec, seen)
        emit(
            dict(
                status=b.status,
                interval_ua=[b.lo, b.hi],
                request_drain_mv=action,
                stop=action is None,
            )
        )
    elif args.cmd == "witness":
        cases = load_cases(folder / "uta_inputs.json")
        emit(examples(cases, args.out, args.spice))
    elif args.cmd == "replay":
        cases = load_cases(folder / "uta_inputs.json")
        if args.id not in cases:
            p.error("unknown case")
        x = cases[args.id]
        spec = replace(Spec(), target=args.target)
        pool, _ = train(cases, x, spec)
        b, steps, grid = acquire(spec, x, pool, args.method, args.budget)
        if args.card:
            if grid is None:
                p.error("cannot export a model for an empty or inconsistent transcript")
            args.card.parent.mkdir(exist_ok=True, parents=True)
            args.card.write_text(card(spec, grid, x["polarity"]))
        emit(
            dict(
                id=args.id,
                interval_ua=None if args.method == "elr" else [b.lo, b.hi],
                status=b.status,
                steps=steps,
                points=len(steps) * x["points_per_sweep"],
                measured_seconds=None,
                method=args.method,
            )
        )
    elif args.cmd == "benchmark":
        cases, labels = inputs(folder)
        raw = None
        if args.raw:
            devices = inventory_uta(args.raw, lock, args.out / "reconstructed")
            for f in ("uta_inputs.json", "uta_scores.json", "uta_sweeps.csv"):
                if (args.out / "reconstructed" / f).read_bytes() != (folder / f).read_bytes():
                    raise RuntimeError(f"raw replay drift in {f}")
            raw = {
                d["code"]: {
                    g: list(zip(range(0, 1860, 10), v, strict=False)) for g, v in d["rows"].items()
                }
                for d in devices.values()
            }
        result = benchmark(cases, labels, spice=args.spice, raw=raw)
        export(result, args.out)
        if args.sensitivity:
            sensitivity(cases, labels, args.out)
        save(args.out / "lower_bound.json", prove())
        emit(result["summary"])


if __name__ == "__main__":
    main()
