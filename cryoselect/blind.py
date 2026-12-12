"""One-request-at-a-time protocol. Only a custodian may call score."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from . import completion
from .benchmark import load_cases, train
from .core import Spec, advice, assess, bounds, number, unique_object
from .mdm import parse_mdm
from .policy import decision_next
from .sources import read_csv
from .tiles import TILE

TRACKS = ("uta", "etest", "mpw")
PROBE = 200
PMOS_FOLLOWUP = 1400


def fingerprint(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def protocol_id():
    root = Path(__file__).parent
    return fingerprint(
        [
            hashlib.sha256((root / p).read_bytes()).hexdigest()
            for p in (
                "blind.py",
                "benchmark.py",
                "core.py",
                "completion.py",
                "mdm.py",
                "policy.py",
                "sources.py",
                "tiles.py",
            )
        ]
    )


def design(track):
    if track not in TRACKS:
        raise ValueError("unsupported experiment")
    return Spec() if track == "uta" else TILE


def start(
    device,
    pol,
    width,
    length,
    budget=None,
    donors=None,
    *,
    track="uta",
    family=None,
    probe=False,
    pmos_followup=False,
    order="decision",
):
    """Build the pre-test state. No held-out current or label is an argument."""
    if not isinstance(device, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", device):
        raise ValueError("expected an anonymous specimen ID")
    if pol not in ("n", "p") or not all(number(x) and x > 0 for x in (width, length)):
        raise ValueError("invalid device")
    spec = design(track)
    if budget is None:
        budget = len(spec.menu)
    if type(budget) is not int or not 1 <= budget <= len(spec.menu):
        raise ValueError(f"budget must be 1-{len(spec.menu)}")
    if type(probe) is not bool or (probe and (track == "uta" or budget != 2)):
        raise ValueError("the optional 200 mV test requires the full 4 K endpoint menu")
    if type(pmos_followup) is not bool or (pmos_followup and (not probe or pol != "p")):
        raise ValueError("the 1400 mV follow-up requires a 4 K pMOS with the 200 mV arm")
    if order not in ("decision", "screened", "polarity"):
        raise ValueError("invalid ordering policy")
    base = pol + "fet_01v8"
    eligible = {base + "_lvt"}
    if track != "uta":
        eligible.add(base)
        if track == "etest" and pol == "p":
            eligible.add(base + "_hvt")
    family = family if family is not None else base + "_lvt"
    if family not in eligible:
        raise ValueError("family does not match the cohort and polarity")
    case = dict(
        id=device,
        group=f"{pol}-{width:g}x{length:g}",
        polarity=pol,
        study="UTA77" if track == "uta" else track,
        family=family,
        temp_K=77 if track == "uta" else 4,
    )
    pool, _ = train(donors or {}, case, spec)
    return dict(
        protocol=protocol_id(),
        id=device,
        pol=pol,
        width_um=width,
        length_um=length,
        track=track,
        family=family,
        probe=probe,
        pmos_followup=pmos_followup,
        order=order,
        budget=budget,
        pool=[list(row) for row in pool],
        transcript=[],
    )


def validate_header(job):
    if (
        set(job)
        != {
            "protocol",
            "id",
            "pol",
            "width_um",
            "length_um",
            "track",
            "family",
            "probe",
            "pmos_followup",
            "order",
            "budget",
            "pool",
            "transcript",
        }
        or job["protocol"] != protocol_id()
        or not isinstance(job["transcript"], list)
    ):
        raise ValueError("unexpected protocol version or fields")
    check = start(
        job["id"],
        job["pol"],
        job["width_um"],
        job["length_um"],
        job["budget"],
        track=job["track"],
        family=job["family"],
        probe=job["probe"],
        pmos_followup=job["pmos_followup"],
        order=job["order"],
    )
    spec = design(job["track"])
    if check["budget"] != job["budget"] or check["family"] != job["family"]:
        raise ValueError("missing trial settings")

    def bad(row):
        return (
            not isinstance(row, list)
            or len(row) != len(spec.drains)
            or any(
                type(t) is not int or (not -1 <= t <= 7 if d in spec.menu else t != -2)
                for d, t in zip(spec.drains, row, strict=True)
            )
        )

    if not isinstance(job["pool"], list) or any(bad(row) for row in job["pool"]):
        raise ValueError("invalid public training table")


def stage_result(job, seen, include_probe=False):
    spec = design(job["track"])
    allowed = set(spec.menu)
    if include_probe:
        allowed.add(PROBE)
    used = {d: v for d, v in seen.items() if d in allowed}
    box = bounds(spec, used)
    screened = (
        completion.inspect(spec, used) if not include_probe and job["order"] != "decision" else None
    )
    seconds = [r["elapsed_s"] for r in job["transcript"] if abs(r["vd_mv"]) in used]
    return dict(
        answer=box.status,
        interval_ua=[box.lo, box.hi],
        sweeps=len(used),
        measured_seconds=sum(seconds) if None not in seconds else None,
        **advice(spec, box, proved_refusal=screened is not None and screened.exhausted),
        **(screened.summary() if screened else {}),
    )


def issue(job, seen):
    spec = design(job["track"])
    b = bounds(spec, seen)
    state = fingerprint(job)
    points = 186 if job["track"] == "uta" else 181
    screened = None
    if job["order"] != "decision" and set(seen) <= set(spec.menu):
        screened = completion.inspect(spec, seen)
    proved = screened is not None and screened.exhausted
    extra = job["probe"] and len(seen) == job["budget"] and b.status == "ambiguous"
    followup = (
        job["pmos_followup"]
        and PROBE in seen
        and PMOS_FOLLOWUP not in seen
        and b.status == "ambiguous"
    )
    if not (extra or followup) and (
        b.status != "ambiguous" or len(seen) >= job["budget"] or (proved and not job["probe"])
    ):
        times = [r["elapsed_s"] for r in job["transcript"]]
        return dict(
            kind="stop",
            state=state,
            answer=b.status,
            interval_ua=[b.lo, b.hi],
            sweeps=len(seen),
            points=points * len(seen),
            measured_seconds=sum(times) if None not in times else None,
            primary=stage_result(job, seen),
            **(
                {"additional": stage_result(job, seen, True)}
                if job["probe"] and PROBE in seen
                else {}
            ),
            **advice(spec, b, proved_refusal=proved),
            **(screened.summary() if screened else {}),
        )
    s = 1 if job["pol"] == "n" else -1
    pool = tuple(tuple(row) for row in job["pool"])
    if followup:
        d = PMOS_FOLLOWUP
    elif extra:
        d = PROBE
    elif screened is not None and screened.active:
        first = completion.polarity_order(spec, job["pol"]) if job["order"] == "polarity" else None
        d = completion.choose(spec, seen, screened, pool, first)
    else:
        # A 4 K extension requires both endpoints even if an early refusal
        # could otherwise be proved. Its extra acquisition cost is explicit.
        d = decision_next(spec, seen, pool)
    request = dict(
        kind="request",
        state=state,
        id=job["id"],
        sequence=len(seen) + 1,
        temp_K=77 if job["track"] == "uta" else 4,
        vd_mv=s * d,
        vg_start_mv=0,
        vg_step_mv=s * 10,
        points=points,
        report_vg_mv=[s * g for g in spec.gates],
        vs_mv=0,
        vb_mv=0,
        phase="pmos_followup" if followup else "additional" if extra else "primary",
    )
    if extra or followup:
        request["primary"] = stage_result(job, seen)
    if followup:
        request["additional"] = stage_result(job, seen, True)
    return request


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


def reference(job, folder):
    """Read signed output data only after the terminal commitment is verified.

    New acquisitions can use CSV. The IC-CAP path is for NIST-compatible
    archive rehearsals. The caller binds this folder to the anonymous ID.
    """
    spec = design(job["track"])
    step = {"uta": 10, "etest": 25, "mpw": 20}[job["track"]]
    maximum = spec.drains[-1]
    expected = list(range(0, maximum + 1, step))
    pol = job["pol"]
    sealed = {}
    if job["track"] != "uta" and (folder / "IDVD.mdm").is_file():
        for sweep in parse_mdm((folder / "IDVD.mdm").read_bytes()):
            if sweep.axis != "VD":
                raise ValueError("transfer data cannot be used for the sealed reference")
            if sweep.body == sweep.source == 0:
                g, row = sweep.magnitude(pol)
                if g in sealed or list(row) != expected:
                    raise ValueError("duplicate gate or invalid reference grid")
                sealed[g] = row
    else:
        for g in spec.gates:
            vg = ("-" if pol == "p" else "") + f"{g / 1000:.2f}".replace(".", "p")
            file = folder / ("idvd_Vg" + vg + ".csv")
            _, mv, row = read_csv(file.read_bytes(), pol, file.name, step_mv=step, stop_mv=maximum)
            if mv != g:
                raise ValueError("wrong reference curve")
            if any(abs(v) > spec.cap for v in row):
                raise ValueError("sealed reference exceeds frozen current limit")
            sealed[g] = dict(zip(expected, row, strict=True))
    if not set(spec.gates) <= sealed.keys():
        raise ValueError("missing reference gate")
    if any(abs(v) > spec.cap for row in sealed.values() for v in row.values()):
        raise ValueError("sealed reference exceeds frozen current limit")
    return min(
        sealed[g][d] / w for g, d, w in zip(spec.gates, spec.compliance, spec.weights, strict=True)
    )


def score(job, frozen, folder, *, initial):
    """Custodian only. Check the commitments BEFORE opening the final curves."""
    if fingerprint(initial) != fingerprint(dict(job, transcript=[])):
        raise ValueError("initial job does not match the custodian's copy")
    stop = next_message(job)
    if stop["kind"] != "stop" or fingerprint(frozen) != fingerprint(stop):
        raise ValueError("missing or modified final commitment")
    spec = design(job["track"])
    ref = reference(job, folder)
    s = 1 if job["pol"] == "n" else -1
    seen = {abs(r["vd_mv"]): [round(s * v, 1) for v in r["id_ua"]] for r in job["transcript"]}
    primary = {d: v for d, v in seen.items() if d in spec.menu}
    answer = assess(spec, bounds(spec, primary), ref)
    if PROBE in seen and job["probe"]:
        answer["additional"] = assess(spec, bounds(spec, {**primary, PROBE: seen[PROBE]}), ref)
    if job["pmos_followup"] and PMOS_FOLLOWUP in seen:
        answer["pmos_followup"] = assess(spec, bounds(spec, seen), ref)
    return dict(id=job["id"], state=stop["state"], **answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    begin = subs.add_parser("start")
    begin.add_argument("id")
    begin.add_argument("pol", choices=("n", "p"))
    begin.add_argument("width", type=float)
    begin.add_argument("length", type=float)
    begin.add_argument("--track", choices=TRACKS, default="uta")
    begin.add_argument("--family", help="device family such as nfet_01v8, default LVT")
    begin.add_argument(
        "--probe-200", action="store_true", help="4 K only, after both endpoints fail to decide"
    )
    begin.add_argument(
        "--pmos-1400",
        action="store_true",
        help="4 K pMOS only, precommit 1400 mV if 200 mV leaves ambiguity",
    )
    begin.add_argument("--order", choices=("decision", "screened", "polarity"), default="decision")
    begin.add_argument("--budget", type=int)
    begin.add_argument("--donors", type=Path)
    for action in ("next", "record", "score"):
        command = subs.add_parser(action)
        command.add_argument("job", type=Path)
        if action == "score":
            command.add_argument("stop", type=Path)
            command.add_argument("folder", type=Path)
            command.add_argument("--initial", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "start":
        default = (
            Path("data/uta_inputs.json")
            if args.track == "uta"
            else Path("data/nist") / (args.track + "_inputs.json")
        )
        result = start(
            args.id,
            args.pol,
            args.width,
            args.length,
            args.budget,
            load_cases(args.donors or default),
            track=args.track,
            family=args.family,
            probe=args.probe_200,
            pmos_followup=args.pmos_1400,
            order=args.order,
        )
    else:
        job = json.loads(args.job.read_text(), object_pairs_hook=unique_object)
        if args.action == "next":
            result = next_message(job)
        elif args.action == "record":
            result = record(job, json.load(sys.stdin, object_pairs_hook=unique_object))
        else:
            result = score(
                job,
                json.loads(args.stop.read_text(), object_pairs_hook=unique_object),
                args.folder,
                initial=json.loads(args.initial.read_text(), object_pairs_hook=unique_object),
            )
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise SystemExit(f"blind protocol rejected input: {exc}") from exc
