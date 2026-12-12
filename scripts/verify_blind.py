"""Check blind-interface decisions against independently generated archive logs."""

import json
from pathlib import Path


def verify():
    for name in ("uta", "nist"):
        log = Path("results/blind") / ("dry_run.json" if name == "uta" else "nist_dry_run.json")
        study = json.loads(log.read_text())
        if study["prospective"]:
            raise ValueError("a historical rehearsal cannot be prospective")
        for track in ["uta"] if name == "uta" else ["etest", "mpw"]:
            result = (
                Path("results") / ("uta" if name == "uta" else f"nist/{track}") / "replays.json"
            )
            replays = {
                r["id"]: r for r in json.loads(result.read_text()) if r["method"] == "decision"
            }
            rows = [r for r in study["results"] if r.get("track", "uta") == track]
            if sorted(r["id"] for r in rows) != sorted(replays):
                raise ValueError("dropped, duplicated or extra rehearsal device")
            for row in rows:
                r = replays[row["id"]]
                keys = ("status", "refused", "wrong", "covered", "loss")
                if any(row[k] != r[k] for k in keys) or r["cost"] != row["sweeps"]:
                    raise ValueError(f"replay drift on {row['id']}")
                if list(map(abs, row["drains_mv"])) != [s["drain_mv"] for s in r["steps"]]:
                    raise ValueError("request order drift")
                if row["measured_seconds"] is not None or study.get("extra_200mv_collected"):
                    raise ValueError("invalid claim about unmeasured data")
            print(
                track,
                len(rows),
                "retrospective records,",
                sum(x["sweeps"] for x in rows),
                "requests",
            )


def verify_screening():
    evidence = json.loads(Path("results/identification/replays.json").read_text())
    for method in ("screened", "polarity"):
        story = json.loads((Path("results/blind") / method / "dry_run.json").read_text())
        logs = {r["id"]: r for r in evidence if r["method"] == method and r["track"] == "uta"}
        if story["order"] != method or story["prospective"] or len(story["results"]) != len(logs):
            raise ValueError("mislabelled dry run")
        paid = 0
        for row in story["results"]:
            r = logs.pop(row["id"])
            if any(
                row[k] != r[k]
                for k in (
                    "status",
                    "proved_full_menu_refusal",
                    "refused",
                    "wrong",
                    "covered",
                    "loss",
                    "measured_seconds",
                )
            ):
                raise ValueError("supplementary dry run drift")
            if r["cost"] != row["sweeps"] or list(map(abs, row["drains_mv"])) != [
                s["drain_mv"] for s in r["steps"]
            ]:
                raise ValueError("supplementary order drift")
            paid += row["sweeps"]
        if logs:
            raise ValueError("unverified rehearsal")
        print(method, "77 K retrospective requests", paid)


if __name__ == "__main__":
    verify()
    verify_screening()
