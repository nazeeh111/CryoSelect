"""Check published evidence from an offline checkout with standard-library Python."""

import csv
import hashlib
import json
import math
import subprocess
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text())


def check():
    total = 0
    for study, n in (("nist/etest", 25), ("nist/mpw", 246), ("nist/rt", 4), ("uta", 22)):
        folder = Path("results") / study
        logs = read(folder / "replays.json")
        summary = read(folder / "summary.json")
        sims = read(folder / "simulations.json")
        errors = read(folder / "curves.json")
        keys = {(r["id"], r["method"]) for r in logs}
        assert len(logs) == len(keys) == len(sims) == len(errors) == 8 * n, study
        assert {(r["id"], r["method"]) for r in sims} == keys
        assert {(r["id"], r["method"]) for r in errors} == keys
        for s in sims:
            assert (
                s["converged"]
                and s["max_kcl_error_ua"] < 0.002
                and s["max_probe_error_ua"] < 0.0002
            )
            assert len(s["abs_vout_mv"]) == 3
        for method, t in summary.items():
            rows = [r for r in logs if r["method"] == method]
            assert t["n"] == len(rows) == t["simulated"] == t["converged"] == n
            assert t["sweeps"] == sum(len(r["steps"]) for r in rows)
            assert t["decided"] == sum(not r["refused"] for r in rows)
            assert t["wrong"] == sum(r["wrong"] for r in rows)
            assert all(r["measured_seconds"] is None for r in rows)
            assert math.isclose(t["mean_loss"], sum(r["loss"] for r in rows) / n)
            if method != "elr":
                assert t["coverage"] == sum(r["covered"] for r in rows) / n
            for r in rows:
                assert r["points"] == (186 if study == "uta" else 181) * r["cost"]
                assert len({s["drain_mv"] for s in r["steps"]}) == r["cost"]
        total += len(sims)
        print(study, len(sims), "DC decks, checks passed")
    assert total == 2376
    aux = read("results/identification/simulations.json")
    assert len(aux) == len({(s["method"], s["id"]) for s in aux}) == 44
    for s in aux:
        assert s["converged"] and s["max_kcl_error_ua"] < 0.002 and s["max_probe_error_ua"] < 0.0002
    logs = read("results/identification/replays.json")
    assert len(logs) == 2 * (25 + 246 + 22)
    for row in read("results/identification/summary.json"):
        group = [r for r in logs if r["track"] == row["track"] and r["method"] == row["method"]]
        assert len(group) == row["n"]
        assert row["sweeps"] == sum(len(r["steps"]) for r in group)
        assert row["lower_bound"] == sum(r["lower_bound"] for r in group)
        assert all(
            r["lower_bound"] <= r["cost"] and r["refused"] == r["proved_full_menu_refusal"]
            for r in group
        )
        assert not any(r["wrong"] or r["measured_seconds"] is not None for r in group)
    print(len(aux), "supplementary 77 K DC decks, checks passed")
    with Path("results/limits/post_lock_proxies.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 69
    assert sum(r["proxy_200mV"] in ("single", "fallback") for r in rows) == 54
    assert sum(r["zero_error"] == "ambiguous" for r in rows) == 65
    for folder, key in (("cards/witness.json", "spice"), ("results/limits/limits.json", "models")):
        assert read(folder)[key]
    # Check that the immutable scientific inputs are represented by unique indices.
    with Path("data/nist/files.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({r["member"] for r in rows}) == 1110
    for r in rows:
        assert len(bytes.fromhex(r["sha256"])) == hashlib.sha256().digest_size
    if Path(".git").exists():
        tracked = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
        forbidden = {
            "private",
            "raw",
            ".work",
            ".stackplus-review",
            "reconstructed",
            ".venv",
            "__pycache__",
        }
        for f in filter(None, tracked):
            p = Path(f)
            assert not (
                set(p.parts) & forbidden
                or p.name.startswith(".env")
                or p.suffix.lower() in (".zip", ".mdm", ".pem", ".xlsx", ".pptx", ".key")
            ), p
            assert not p.is_symlink(), p
            if p.suffix.lower() not in (".pdf", ".png", ".gz"):
                text = p.read_text()
                assert "/Users/" not in text.replace('"/Users/"', ""), p
                assert "BEGIN PRIVATE KEY" not in text.replace('"BEGIN PRIVATE KEY"', ""), p
    print(
        "Verified",
        total + len(aux),
        "archived operating-point records. No live simulation in this check.",
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("release checks need assertions enabled")
    check()
