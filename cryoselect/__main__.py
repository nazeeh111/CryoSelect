"""CLI for offline replays, raw inventories and checks."""

import argparse
import json
import sys
from dataclasses import replace
from decimal import InvalidOperation
from pathlib import Path

from . import completion
from .benchmark import acquire, benchmark, export, inputs, load_cases, sensitivity, train
from .core import Spec, advice
from .core import unique_object as unique_object
from .planning import plan
from .policy import METHODS
from .sources import fetch_nist, fetch_uta, inventory_uta, save
from .spice import card
from .witness import examples, prove, representative


def emit(value):
    print(json.dumps(value, indent=2, sort_keys=True, allow_nan=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest="cmd", required=True)
    fetch = actions.add_parser("fetch", help="download and verify public inputs")
    fetch.add_argument("source", choices=("nist", "uta"))
    fetch.add_argument("folder", type=Path)
    fetch.add_argument(
        "--archive", type=Path, help="import NIST bulk ZIP or pinned UTA ZIP instead of fetching"
    )
    inv = actions.add_parser("inventory", help="verify raw data and rebuild summaries")
    inv.add_argument("source", choices=("nist", "uta"))
    inv.add_argument("folder", type=Path)
    inv.add_argument("--out", type=Path, default=Path(".work/data"))
    check = actions.add_parser("witness", help="construct competing fits and dense refusals")
    check.add_argument("--out", type=Path, default=Path(".work/cards"))
    check.add_argument("--spice", action="store_true")
    actions.add_parser("bound", help="exhaust the three-bit hard instance")
    plan_parser = actions.add_parser(
        "plan",
        help="check an exact decimal job on stdin",
        description="Read a JSON object with spec and seen, optionally budget and polarity. "
        "Return a decision, request or abstention. Compare interval_ua_exact with "
        "target_ua_exact before rounding. See docs/evaluation.md.",
    )
    plan_parser.add_argument(
        "--method",
        choices=("decision", "grid", "direct", "uncertainty", "screened", "polarity"),
        default="decision",
    )
    case = actions.add_parser("replay", help="acquire from one NIST or 77 K record")
    case.add_argument("id")
    case.add_argument(
        "--method", choices=(*METHODS, "high-first", "screened", "polarity"), default="decision"
    )
    case.add_argument("--budget", type=int)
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
        try:
            if args.source == "nist":
                fetch_nist(args.folder, args.archive)
            else:
                fetch_uta(args.folder, lock, args.archive)
        except OSError as exc:
            p.error(
                f"{exc}. Check the source and permissions or supply --archive. See data/README.md."
            )
    elif args.cmd == "inventory":
        if args.source == "uta":
            inventory_uta(args.folder, lock, args.out)
        else:
            from .nist import inventory_nist

            inventory_nist(args.folder, args.out)
    elif args.cmd == "bound":
        emit(prove())
    elif args.cmd == "plan":
        try:
            emit(plan(sys.stdin, args.method))
        except (ValueError, KeyError, TypeError, OverflowError, InvalidOperation) as exc:
            plan_parser.error(str(exc))
    elif args.cmd == "witness":
        cases = load_cases(folder / "uta_inputs.json")
        emit(examples(cases, args.out, args.spice))
    elif args.cmd == "replay":
        from .tiles import TILE, TRACKS

        trial = args.id.split("-", 1)[0]
        if trial in TRACKS:
            source = folder / "nist" / (trial + "_inputs.json")
            default = TILE
        else:
            source = folder / "uta_inputs.json"
            default = Spec()
        cases = load_cases(source)
        if args.id not in cases:
            p.error("unknown case")
        x = cases[args.id]
        spec = replace(default, target=args.target)
        if args.budget is not None and not 0 <= args.budget <= len(spec.menu):
            p.error(f"budget must be between zero and {len(spec.menu)} for this record")
        pool, _ = train(cases, x, spec)
        state = None
        if args.method in ("screened", "polarity"):
            first = (
                completion.polarity_order(spec, x["polarity"])
                if args.method == "polarity"
                else None
            )
            state, steps, acquired = completion.run(
                spec, x["columns"].__getitem__, pool, first=first, budget=args.budget
            )
            b = state.box
            grid = representative(spec, acquired) if acquired and b.status != "mismatch" else None
        else:
            b, steps, grid = acquire(spec, x, pool, args.method, args.budget)
        if args.card:
            if grid is None:
                p.error("cannot export a model for an empty or inconsistent transcript")
            args.card.parent.mkdir(exist_ok=True, parents=True)
            args.card.write_text(card(spec, grid, x["polarity"]))
        emit(
            dict(
                id=args.id,
                study=x["study"],
                temp_K=x["temp_K"],
                threshold_ua=spec.target,
                interval_ua=None if args.method == "elr" else [b.lo, b.hi],
                status=b.status,
                steps=steps,
                points=len(steps) * x["points_per_sweep"],
                measured_seconds=None,
                method=args.method,
                **advice(
                    spec,
                    b,
                    point_only=args.method == "elr",
                    proved_refusal=state is not None and state.exhausted,
                ),
                **(state.summary() if state else {}),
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
    try:
        main()
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        raise SystemExit(f"cryoselect: {exc}") from exc
