"""A message protocol, not instrument control. The lab alone holds the final curves."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from .benchmark import load_cases, train
from .core import Spec, assess, bounds, number
from .policy import decision_next
from .sources import read_csv


def fingerprint(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def protocol_id():
    root = Path(__file__).parent
    return fingerprint(
        [
            hashlib.sha256((root / p).read_bytes()).hexdigest()
            for p in ("blind.py", "benchmark.py", "core.py", "policy.py", "sources.py")
        ]
    )


def start(device, pol, width, length, budget=6, donors=None):
    """Freeze the public, pre-test state. No unrevealed case is an argument."""
    if not isinstance(device, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", device):
        raise ValueError("expected an anonymous specimen ID")
    if pol not in ("n", "p") or not all(number(x) and x > 0 for x in (width, length)):
        raise ValueError("invalid device")
    if type(budget) is not int or budget not in range(1, 7):
        raise ValueError("budget must be 1-6")
    case = dict(
        id=device,
        group=f"{pol}-{width:g}x{length:g}",
        polarity=pol,
        study="UTA77",
        family=pol + "fet_01v8_lvt",
        temp_K=77,
    )
    pool, _ = train(donors or {}, case, Spec())
    return dict(
        protocol=protocol_id(),
        id=device,
        pol=pol,
        width_um=width,
        length_um=length,
        budget=budget,
        pool=[list(row) for row in pool],
        transcript=[],
    )


def validate_header(job):
    if (
        set(job)
        != {"protocol", "id", "pol", "width_um", "length_um", "budget", "pool", "transcript"}
        or job["protocol"] != protocol_id()
        or not isinstance(job["transcript"], list)
    ):
        raise ValueError("unexpected protocol version or fields")
    start(job["id"], job["pol"], job["width_um"], job["length_um"], job["budget"])
    if not isinstance(job["pool"], list) or any(
        not isinstance(row, list)
        or len(row) != 6
        or any(type(t) is not int or not -1 <= t <= 7 for t in row)
        for row in job["pool"]
    ):
        raise ValueError("invalid public training table")


def issue(job, seen):
    spec = Spec()
    b = bounds(spec, seen)
    state = fingerprint(job)
    if b.status != "ambiguous" or len(seen) >= job["budget"]:
        times = [r["elapsed_s"] for r in job["transcript"]]
        return dict(
            kind="stop",
            state=state,
            answer=b.status,
            interval_ua=[b.lo, b.hi],
            sweeps=len(seen),
            points=186 * len(seen),
            measured_seconds=sum(times) if None not in times else None,
        )
    s = 1 if job["pol"] == "n" else -1
    pool = tuple(tuple(row) for row in job["pool"])
    d = decision_next(spec, seen, pool)
    return dict(
        kind="request",
        state=state,
        id=job["id"],
        sequence=len(seen) + 1,
        temp_K=77,
        vd_mv=s * d,
        vg_start_mv=0,
        vg_step_mv=s * 10,
        points=186,
        report_vg_mv=[s * g for g in spec.gates],
        vs_mv=0,
        vb_mv=0,
    )


def accept(request, response, seen):
    """Reject additional curves, reordered responses and wrong signed bias."""
    if (
        request["kind"] != "request"
        or not isinstance(response, dict)
        or set(response) != {"state", "vd_mv", "id_ua", "elapsed_s"}
        or response["state"] != request["state"]
        or type(response["vd_mv"]) is not int
        or response["vd_mv"] != request["vd_mv"]
    ):
        raise ValueError("unsolicited, stale or out-of-menu response")
    values = response["id_ua"]
    if not isinstance(values, list) or len(values) != 3 or not all(number(x) for x in values):
        raise ValueError("expected exactly three signed currents in microamperes")
    seconds = response["elapsed_s"]
    if seconds is not None and (not number(seconds) or seconds <= 0):
        raise ValueError("invalid duration")
    s = 1 if request["vd_mv"] > 0 else -1
    if any(abs(v) > Spec().cap for v in values):
        raise ValueError("outside measurement range, stop and document the invalid run")
    seen[abs(request["vd_mv"])] = [round(s * v, 1) for v in values]


def next_message(job):
    validate_header(job)
    prefix = dict(job, transcript=[])
    seen = {}
    for message in job["transcript"]:
        accept(issue(prefix, seen), message, seen)
        prefix["transcript"].append(message)
    return issue(prefix, seen)


def record(job, response):
    accept(next_message(job), response, {})
    return dict(job, transcript=job["transcript"] + [response])


def score(job, frozen, folder):
    """Custodian-side only. Verify the final record BEFORE opening curves."""
    stop = next_message(job)
    if stop["kind"] != "stop" or frozen != stop:
        raise ValueError("missing or modified final commitment")
    spec = Spec()
    refs = []
    for g, d, w in zip(spec.gates, spec.compliance, spec.weights, strict=False):
        pol = job["pol"]
        vg = ("-" if pol == "p" else "") + f"{g / 1000:.2f}".replace(".", "p")
        file = folder / ("idvd_Vg" + vg + ".csv")
        _, mv, row = read_csv(file.read_bytes(), pol, file.name)
        if mv != g:
            raise ValueError("wrong reference curve")
        if any(abs(v) > spec.cap for v in row):
            raise ValueError("sealed reference exceeds frozen current limit")
        refs.append(row[d // 10] / w)
    s = 1 if job["pol"] == "n" else -1
    seen = {abs(r["vd_mv"]): [round(s * v, 1) for v in r["id_ua"]] for r in job["transcript"]}
    result = assess(spec, bounds(spec, seen), min(refs))
    return dict(id=job["id"], state=stop["state"], **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    start_cmd = subs.add_parser("start")
    start_cmd.add_argument("id")
    start_cmd.add_argument("pol", choices=("n", "p"))
    start_cmd.add_argument("width", type=float)
    start_cmd.add_argument("length", type=float)
    start_cmd.add_argument("--budget", type=int, default=6)
    start_cmd.add_argument("--donors", type=Path, default=Path("data/uta_inputs.json"))
    for action in ("next", "record", "score"):
        command = subs.add_parser(action)
        command.add_argument("job", type=Path)
        if action == "score":
            command.add_argument("stop", type=Path)
            command.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "start":
        result = start(
            args.id, args.pol, args.width, args.length, args.budget, load_cases(args.donors)
        )
    else:
        job = json.loads(args.job.read_text())
        if args.action == "next":
            result = next_message(job)
        elif args.action == "record":
            result = record(job, json.load(sys.stdin))
        else:
            result = score(job, json.loads(args.stop.read_text()), args.folder)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
