"""Run the lab and planner interfaces on historical records. No prospective claim."""

import argparse
import csv
from pathlib import Path

from .benchmark import inputs
from .blind import next_message, record, score, start
from .sources import read_csv, save, uta_hashes, verify


def exercise(source, out, data=Path("data"), order="decision"):
    cases, labels = inputs(data)
    files = {}
    hashes = uta_hashes(data / "uta_blobs.txt")
    with (data / "uta_sweeps.csv").open() as stream:
        for row in csv.DictReader(stream):
            files[row["device"], row["axis"], int(row["fixed_abs_mV"])] = row["source"]
    results = []
    for uid, case in cases.items():
        pol = case["polarity"]
        job = start("dry-" + uid, pol, case["w_um"], case["l_um"], donors=cases, order=order)
        cold = dict(job)
        history = []
        while True:
            request = next_message(job)
            if request["kind"] == "stop":
                break
            # Lab process: open only the requested gate sweep.
            d = abs(request["vd_mv"])
            name = files[uid, "Vg", d]
            f = source / name
            content = verify(f, hashes[name], git=True)
            _, _, vec = read_csv(content, pol, f.name)
            s = 1 if pol == "n" else -1
            reply = dict(
                state=request["state"],
                vd_mv=request["vd_mv"],
                id_ua=[s * round(vec[abs(g) // 10], 1) for g in request["report_vg_mv"]],
                elapsed_s=None,
            )
            history.append(request)
            job = record(job, reply)
        # Freeze before accessing held-out curves. The laboratory retains these.
        folder = (source / files[uid, "Vd", 1110]).parent
        for g in (1110, 1480, 1850):
            name = files[uid, "Vd", g]
            verify(source / name, hashes[name], git=True)
        audit = score(job, request, folder, initial=cold)
        if audit["truth"] != ("single" if labels[uid]["reference_ua"] >= 100 else "fallback"):
            raise RuntimeError("custodian reference disagreement")
        results.append(
            dict(
                id=uid,
                drains_mv=[r["vd_mv"] for r in history],
                measured_seconds=request["measured_seconds"],
                sweeps=request["sweeps"],
                status=request["answer"],
                proved_full_menu_refusal=request.get("proved_full_menu_refusal"),
                **{k: audit[k] for k in ("wrong", "refused", "covered", "loss")},
            )
        )
        if uid in ("U01", "U09", "U10"):
            save(
                out / (uid + ".json"),
                dict(
                    initial=cold,
                    requests=history,
                    final=job,
                    stop=request,
                    retrospective_audit=audit,
                ),
            )
    save(
        out / "dry_run.json",
        dict(source="UTA77 archive", order=order, prospective=False, results=results),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, default=Path(".work/dry"))
    p.add_argument("--order", choices=("decision", "screened", "polarity"), default="decision")
    args = p.parse_args()
    exercise(args.source, args.out, order=args.order)
