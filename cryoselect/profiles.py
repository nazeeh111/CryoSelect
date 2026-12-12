"""Audit who receives a decision, plus a terminal loss sensitivity analysis."""

import argparse
import csv
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import mean

from .benchmark import acquire, inputs, train
from .core import Spec, advice, assess
from .sources import write_csv
from .tiles import TILE


def summarize_groups(out, data=Path("data"), proxies=Path("results/limits/post_lock_proxies.csv")):
    groups = []
    prices = []
    diagnostic = []
    with proxies.open() as f:
        cross = {r["id"]: r for r in csv.DictReader(f)}
    for track in ("etest", "mpw", "uta"):
        spec = Spec() if track == "uta" else TILE
        cases, labels = inputs(data if track == "uta" else data / "nist", track)
        records = []
        for uid, c in cases.items():
            pool, _ = train(cases, c, spec)
            b, steps, _ = acquire(spec, c, pool, "decision")
            if track != "uta":
                expected = 100 if c["polarity"] == "n" else 1800
                if steps[0]["drain_mv"] != expected:
                    raise ValueError("first-action polarity equivalence no longer holds")
            ref = labels[uid]["reference_ua"]
            records.append((c, b, steps, ref))
        for pol in ("all", "n", "p"):
            rows = [r for r in records if pol == "all" or r[0]["polarity"] == pol]
            groups.append(
                dict(
                    track=track,
                    polarity=pol,
                    n=len(rows),
                    reference_qualified=sum(y >= spec.target for _, _, _, y in rows),
                    single=sum(b.status == "single" for _, b, _, _ in rows),
                    single_on_first=sum(
                        b.status == "single" and len(s) == 1 for _, b, s, _ in rows
                    ),
                    fallback=sum(b.status == "fallback" for _, b, _, _ in rows),
                    fallback_on_first=sum(
                        b.status == "fallback" and len(s) == 1 for _, b, s, _ in rows
                    ),
                    refused=sum(b.status in ("ambiguous", "mismatch") for _, b, _, _ in rows),
                    qualified_refused=sum(
                        y >= spec.target and b.status in ("ambiguous", "mismatch")
                        for _, b, _, y in rows
                    ),
                )
            )
            if track == "uta":
                continue
            unresolved = [(cross[c["id"]], y) for c, b, _, y in rows if b.status == "ambiguous"]
            for key in (
                "proxy_200mV",
                "proxy_600mV",
                "proxy_1400mV",
                "proxy_200_1400mV",
                "all_three",
            ):
                counts = Counter(r[key] for r, _ in unresolved)
                diagnostic.append(
                    dict(
                        track=track,
                        polarity=pol,
                        proxy=key,
                        n=len(unresolved),
                        additional_single=counts["single"],
                        additional_fallback=counts["fallback"],
                        still_ambiguous=counts["ambiguous"],
                        mismatch=counts["mismatch"],
                        qualified_selected=sum(
                            r[key] == "single" and y >= spec.target for r, y in unresolved
                        ),
                    )
                )
        # Use exactly the original action paths. Only the final treatment of
        # an ambiguous interval is varied. These are not additional lab tests.
        for charge in (0.0, 0.005, 0.01, 0.025, 0.05, 0.10, 0.25):
            for rule in ("certificate", "minimax"):
                results = []
                for _, b, _, y in records:
                    test = replace(spec, refusal=charge)
                    decision = b
                    if rule == "minimax" and b.status == "ambiguous":
                        risk = advice(test, b)["worst_loss"]
                        if min(risk["single"], risk["fallback"]) < charge:
                            decision = replace(
                                b,
                                status="single"
                                if risk["single"] < risk["fallback"]
                                else "fallback",
                            )
                    results.append(assess(test, decision, y))
                accepted = [r for r in results if not r["refused"]]
                prices.append(
                    dict(
                        track=track,
                        terminal=rule,
                        charge=charge,
                        decided=len(accepted),
                        wrong=sum(r["wrong"] for r in accepted),
                        refused=len(results) - len(accepted),
                        mean_regret_decided=mean(r["regret"] for r in accepted)
                        if accepted
                        else None,
                        mean_loss=mean(r["loss"] for r in results),
                    )
                )
    write_csv(out / "selection.csv", groups)
    write_csv(out / "extra_probe.csv", diagnostic)
    write_csv(out / "prices.csv", prices)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(".work/sensitivity"))
    p.add_argument("--proxies", type=Path, default=Path("results/limits/post_lock_proxies.csv"))
    args = p.parse_args()
    summarize_groups(args.out, proxies=args.proxies)
