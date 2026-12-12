"""From a clean checkout, rerun policies, refusals, adversarial fits and scores."""

import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path


def read(file):
    return json.loads(file.read_text())


def matches(want, have, label):
    if isinstance(want, dict):
        if not isinstance(have, dict) or want.keys() != have.keys():
            raise ValueError(f"{label}: keys differ")
        for key in want:
            matches(want[key], have[key], label + "." + key)
    elif isinstance(want, list):
        if not isinstance(have, list) or len(want) != len(have):
            raise ValueError(f"{label}: list length differs")
        for k, (a, b) in enumerate(zip(want, have, strict=True)):
            matches(a, b, f"{label}[{k}]")
    elif type(want) is float and type(have) in (float, int):
        if not math.isclose(want, have, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(f"{label}: {want} vs {have}")
    elif want != have or type(want) is not type(have):
        raise ValueError(f"{label}: {want} vs {have}")


def invoke(*args):
    cmd = [sys.executable, *map(str, args)]
    print(" ", *cmd, flush=True)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    if p.returncode:
        print(p.stdout[-2500:], file=sys.stderr)
        p.check_returncode()
    return p.stdout


def cli(*args):
    return json.loads(invoke("-m", "cryoselect", *args))


def compare_csv(archived, rebuilt):
    """Allow harmless changes to the last printed digit between Python versions."""

    def load(path):
        with path.open(newline="") as f:
            return list(csv.reader(f))

    for i, (a, b) in enumerate(zip(load(archived), load(rebuilt), strict=True), 1):
        for x, y in zip(a, b, strict=True):
            if x == y:
                continue
            try:
                same = math.isclose(float(x), float(y), rel_tol=1e-10, abs_tol=1e-10)
            except ValueError:
                same = False
            if not same:
                raise ValueError(f"{archived} row {i}: {x} vs {y}")


def check_cards(reference, built, key, spice, *, raw=True):
    """Compare the analytic fits and require simulated reversals when requested."""
    archived = read(reference / key)
    actual = read(built / key)
    if not raw:
        archived.pop("nominal_held_out_ua", None)
    for name, model in archived["models"].items():
        live = actual["models"][name]
        expected_op = model.pop("op")
        got_op = live.pop("op", None)
        model.pop("dc_max_error_ua", None)
        live.pop("dc_max_error_ua", None)
        if spice:
            if (
                not got_op
                or not got_op["converged"]
                or got_op["load_choice"] != expected_op["load_choice"]
            ):
                raise ValueError(f"failed circuit reversal on {name}")
            if abs(got_op["capacity_ua"] - expected_op["capacity_ua"]) > 0.001:
                raise ValueError(f"clamped current drift on {name}")
    matches(archived, actual, key)


def compare_logs(archive, rebuilt, spice, raw):
    for name in ["replays", "folds"] + (["curves"] if raw else []):
        matches(
            read(archive / (name + ".json")), read(rebuilt / (name + ".json")), str(archive / name)
        )
    if spice:
        # Solver residuals need not be bit-identical across machines.
        actual = read(rebuilt / "simulations.json")
        expected = read(archive / "simulations.json")
        for a, b in zip(expected, actual, strict=True):
            for key in ("id", "method", "load_choice", "converged"):
                if a[key] != b[key] or not b["converged"]:
                    raise ValueError(f"{key} drift on {a['id']}")
            if (
                max(abs(x - y) for x, y in zip(a["abs_vout_mv"], b["abs_vout_mv"], strict=True))
                > 0.01
            ):
                raise ValueError(f"load voltage drift on {a['id']}")
    want, have = read(archive / "summary.json"), read(rebuilt / "summary.json")
    for row in want.values():
        if not spice:
            row.pop("simulated")
            row.pop("converged")
        if not raw:
            row.pop("median_curve_nmae")
    matches(want, have, str(archive / "summary"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spice", action="store_true", help="simulate all ten counterexample cards")
    p.add_argument(
        "--all-spice", action="store_true", help="also run every method and record in ngspice"
    )
    p.add_argument("--nist", type=Path, help="verified NIST distribution directory")
    p.add_argument("--uta", type=Path, help="pinned repository with cryo_data/")
    opt = p.parse_args()
    base = Path(".work")
    base.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="reproduction-", dir=base))
    print("Evidence folder", out)
    sims = ["--spice"] if opt.all_spice else []
    example = ["--spice"] if opt.spice or opt.all_spice else []
    print(invoke("scripts/check_release.py"), end="")
    print(invoke("scripts/verify_blind.py"), end="")
    print(invoke("scripts/verify_minimum.py"), end="")
    matches(read(Path("results/lower_bound.json")), cli("bound"), "hard instances")
    report = cli("witness", "--out", out / "cards", *example)
    expected = read(Path("cards/witness.json"))
    expected.pop("spice")
    report.pop("spice", None)
    matches(expected, report, "77 K witness")
    invoke("-m", "cryoselect.limits", "--out", out / "limits", *example)
    invoke(
        "-m",
        "cryoselect.diagnostics",
        *([opt.uta] if opt.uta else []),
        "--out",
        out / "details",
        *example,
    )
    check_cards(Path("results/limits"), out / "limits", "limits.json", example)
    check_cards(Path("results/details"), out / "details", "offgrid.json", example, raw=opt.uta)
    matches(
        read(Path("results/details/posthoc.json")),
        read(out / "details/posthoc.json"),
        "static optima",
    )
    for group, reference in (
        ("cards", Path("cards")),
        ("limits", Path("results/limits")),
        ("details", Path("results/details")),
    ):
        for path in sorted([*reference.glob("*.inc"), *reference.glob("*.cir")]):
            if (out / group / path.name).read_bytes() != path.read_bytes():
                raise ValueError("card drift " + path.name)
    for uid, ans, k in [
        ("U01", "single", 1),
        ("U09", "abstain", 6),
        ("U13", "abstain", 6),
        ("etest-nfet_01v8-8392_11_12", "abstain", 2),
    ]:
        trial = cli("replay", uid)
        if trial["action"] != ans or len(trial["steps"]) != k:
            raise ValueError("stopping rule drift " + uid)
    if cli("replay", "U10", "--budget", 1)["action"] != "abstain":
        raise ValueError("U10 must refuse at one sweep")
    if cli("replay", "U10", "--budget", 3)["action"] != "fallback":
        raise ValueError("U10 should identify fallback after three sweeps")
    for method, uid, k in (
        ("screened", "U09", 5),
        ("screened", "U13", 4),
        ("polarity", "U09", 4),
        ("polarity", "U13", 4),
    ):
        partial = cli("replay", uid, "--method", method, "--budget", k - 1)
        full = cli("replay", uid, "--method", method)
        if partial["proved_full_menu_refusal"] or not partial["active_drains_mv"]:
            raise ValueError(f"premature proof of refusal on {uid}")
        if (
            not full["proved_full_menu_refusal"]
            or full["action"] != "abstain"
            or len(full["steps"]) != k
        ):
            raise ValueError(f"invalid proof of refusal on {uid}")
    invoke("-m", "cryoselect.identification", "--out", out / "identification", *sims)
    for name in ("summary", "certificates", "replays"):
        matches(
            read(Path("results/identification") / (name + ".json")),
            read(out / "identification" / (name + ".json")),
            name,
        )
    compare_csv(Path("results/identification/summary.csv"), out / "identification/summary.csv")
    if opt.all_spice:
        archive = read(Path("results/identification/simulations.json"))
        live = read(out / "identification/simulations.json")
        for a, b in zip(archive, live, strict=True):
            if (
                any(a[k] != b[k] for k in ("id", "method", "load_choice", "converged"))
                or not b["converged"]
                or any(
                    abs(x - y) > 0.01
                    for x, y in zip(a["abs_vout_mv"], b["abs_vout_mv"], strict=True)
                )
            ):
                raise ValueError("supplemental simulation drift")
    raw4 = ["--raw", opt.nist] if opt.nist else []
    raw77 = ["--raw", opt.uta] if opt.uta else []
    invoke("-m", "cryoselect.tiles", "--out", out / "nist", *raw4, *sims)
    for track in ("mpw", "etest", "rt"):
        compare_logs(Path("results/nist") / track, out / "nist" / track, opt.all_spice, opt.nist)
    matches(
        read(Path("results/nist/temperature_holdout.json")),
        read(out / "nist/temperature_holdout.json"),
        "temperature holdout",
    )
    invoke("-m", "cryoselect", "benchmark", "--sensitivity", "--out", out / "uta", *raw77, *sims)
    compare_logs(Path("results/uta"), out / "uta", opt.all_spice, opt.uta)
    for name in ("targets.csv", "budgets.csv", "stress.csv"):
        compare_csv(Path("results/uta") / name, out / "uta" / name)
    invoke("-m", "cryoselect.sensitivity", "--out", out / "sensitivity")
    invoke("-m", "cryoselect.profiles", "--out", out / "sensitivity")
    for path in sorted(Path("results/sensitivity").glob("*.csv")):
        compare_csv(path, out / "sensitivity" / path.name)
    if opt.nist:
        invoke("-m", "cryoselect.rehearse", opt.nist, "--out", out / "blind")
        matches(
            read(Path("results/blind/nist_dry_run.json")),
            read(out / "blind/nist_dry_run.json"),
            "NIST blind",
        )
        # Rebuild 4 K endpoint fits without writing into the checkout's data.
        invoke(
            "-m",
            "cryoselect.limits",
            "--raw",
            opt.nist,
            "--data",
            out / "nist/reconstructed",
            "--out",
            out / "derived4",
        )
        matches(
            read(Path("data/nist/anchors.json")),
            read(out / "derived4/anchors.json"),
            "anchors",
        )
        compare_csv(
            Path("results/limits/post_lock_proxies.csv"), out / "derived4/post_lock_proxies.csv"
        )
    if opt.uta:
        for order in ("decision", "screened", "polarity"):
            sub = Path("blind") if order == "decision" else Path("blind") / order
            invoke("-m", "cryoselect.dryrun", opt.uta, "--out", out / sub, "--order", order)
            for name in ("dry_run", "U01", "U09", "U10"):
                matches(
                    read(Path("results") / sub / (name + ".json")),
                    read(out / sub / (name + ".json")),
                    name,
                )
        compare_csv(Path("results/details/crossings.csv"), out / "details/crossings.csv")
        matches(
            read(Path("results/details/coverage.json")),
            read(out / "details/coverage.json"),
            "coverage",
        )
    if opt.uta and opt.nist:
        invoke("-m", "cryoselect.fulltrace", opt.nist, opt.uta, "--out", out / "fulltrace")
        for name in ("summary.csv", "records.csv"):
            compare_csv(Path("results/fulltrace") / name, out / "fulltrace" / name)
    print("All acquisition traces, scores, fit reversals and refusal checks agree.")
    if opt.all_spice:
        print("Live benchmark decks: 2376 base and 44 additional at 77 K.")
    print(
        "Live SPICE:",
        "full benchmark" if opt.all_spice else "witnesses" if opt.spice else "not requested",
    )


if __name__ == "__main__":
    main()
