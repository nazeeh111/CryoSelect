"""Inventory before replay. Never combine archives by transistor name."""

import re
import zipfile
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from .layout import SECTIONS, layout
from .mdm import parse_mdm
from .sources import NIST, digest, save, verify, write_csv

ETEST = re.compile(
    r"sky130_fd_pr__(.+?)_w([0-9p.]+)u_l([0-9p.]+)u_m(\d+)"
    r"\(([\d_]+)_(IDV[DG])\)_([\d.]+)K\.mdm$",
    re.I,
)
MPW = re.compile(r"(\d+_\d+)_(IDV[DG])\.mdm$", re.I)
RT = re.compile(r"W(\d+u\d+)_L(\d+u\d+)_(IDV[DG])\.mdm$", re.I)


def identify(tile, name):
    """Prefer explicit labels. Do not convert a site number to W/L."""
    path = PurePosixPath(name.replace("\\", "/"))
    if tile == "ETest":
        m = ETEST.fullmatch(path.name)
        if m:
            family, w, length, mult, site, curve, temp = m.groups()
            return dict(
                tile=tile,
                family=family,
                site=site,
                w_um=float(w.replace("p", ".")),
                l_um=float(length.replace("p", ".")),
                mult=int(mult),
                temperature=temp + " K",
                provenance="filename",
                curve=curve.upper(),
            )
    elif tile == "MPW-5":
        match = MPW.fullmatch(path.name)
        if match and "transistormodule" in name.lower():
            return dict(
                tile=tile,
                family=path.parent.name,
                site=match[1],
                w_um="",
                l_um="",
                mult="",
                temperature="unresolved",
                provenance="module position",
                curve=match[2].upper(),
            )
        match = RT.fullmatch(path.name)
        if match and "rt-for reference only" in name.lower():
            return dict(
                tile=tile,
                family=path.parent.name,
                site=path.stem.rsplit("_", 1)[0],
                w_um=float(match[1].replace("u", ".")),
                l_um=float(match[2].replace("u", ".")),
                mult="",
                temperature="RT",
                provenance="reference folder",
                curve=match[3].upper(),
            )
    return None


def group_key(row):
    return tuple(row[k] for k in ("tile", "family", "site", "w_um", "l_um", "mult", "temperature"))


def summarize_files(records):
    groups = defaultdict(list)
    for rec in records:
        scope = (rec["tile"], rec["temperature"], rec["family"])
        groups[scope].append(rec)
    rows = []
    for (tile, temp, family), items in sorted(groups.items()):
        types = defaultdict(list)
        for x in items:
            types[group_key(x)].append(x["curve"])
        geometries = {(x["w_um"], x["l_um"]) for x in items if x["w_um"] != ""}
        rows.append(
            dict(
                tile=tile,
                temperature=temp,
                family=family,
                keys=len(types),
                paired=sum(sorted(v) == ["IDVD", "IDVG"] for v in types.values()),
                files=len(items),
                known_geometries=len(geometries),
                w_by_l_um="|".join(f"{w:g}x{length:g}" for w, length in sorted(geometries)),
            )
        )
    return rows


def inventory_nist(folder, out):
    """Return all raw sweep objects keyed by exact study and device metadata."""
    for name, sha in NIST.items():
        verify(folder / name, sha)
    files, records, blocks, errors = [], [], [], []
    grouped = defaultdict(list)
    for name in NIST:
        if not name.endswith(".zip"):
            continue
        tile = "ETest" if name.startswith("ETest") else "MPW-5"
        with zipfile.ZipFile(folder / name) as z:
            if tile == "MPW-5":
                positions = layout(z.read("MPW-5 Test Tile/Module Layout Coding.xlsx"))
                rt_names = {v[1]: k for k, v in SECTIONS.items() if v[1]}
                if b"23_4" not in z.read(
                    "MPW-5 Test Tile/transistormodule/nthin_lvt/readme.txt"
                ) or b"17_6" not in z.read("MPW-5 Test Tile/transistormodule/pthin/readme.txt"):
                    raise ValueError("unexpected quality notes")
            for info in z.infolist():
                if info.is_dir():
                    continue
                path = info.filename
                data = z.read(info)
                rec = identify(tile, path)
                role = "dc" if rec else "other"
                files.append(
                    dict(tile=tile, member=path, size=len(data), sha256=digest(data), role=role)
                )
                if rec is None:
                    if re.search("IDV[DG].*mdm$", path, re.I):
                        errors.append(dict(path=path, reason="unmapped device name"))
                    continue
                if tile == "MPW-5" and rec["temperature"] == "unresolved":
                    loc = positions[rec["site"]]
                    if loc["directory"] != rec["family"]:
                        raise ValueError(f"map mismatch in {path}")
                    rec.update(
                        family=loc["family"],
                        w_um=loc["w_um"],
                        l_um=loc["l_um"],
                        provenance="FETModules!B" + str(loc["row"]),
                        temperature="4 K",
                    )
                if rec["temperature"] == "RT":
                    rec["family"] = rt_names.get(rec["family"], rec["family"])
                if rec["site"] == "23_4" and tile == "MPW-5":
                    rec["use"] = "exclude: archive issue"
                elif "01v8" not in rec["family"]:
                    rec["use"] = "inventory: other family"
                elif rec["temperature"] == "RT":
                    rec["use"] = "RT reference"
                else:
                    rec["use"] = "4 K replay"
                records.append(dict(**rec, member=path))
                try:
                    sweeps = list(parse_mdm(data))
                    for sweep in sweeps:
                        if sweep.axis != rec["curve"][-2:]:
                            raise ValueError("filename disagrees with swept axis")
                    for sweep in sweeps:
                        blocks.append(dict(**rec, member=path, **sweep.summary()))
                        grouped[group_key(rec)].append(sweep)
                except (ValueError, IndexError, KeyError) as exc:
                    errors.append(dict(path=path, reason=str(exc)))
    measured = {r["site"] for r in records if r["tile"] == "MPW-5" and r["temperature"] == "4 K"}
    if set(positions) - measured != {"17_6"}:
        raise ValueError("unexplained gap in module map")
    out.mkdir(parents=True, exist_ok=True)
    write_csv(
        out / "layout.csv",
        [
            dict(
                site=site,
                **loc,
                status="disconnected; no files"
                if site == "17_6"
                else "flagged"
                if site == "23_4"
                else "measured",
            )
            for site, loc in positions.items()
        ],
    )
    grouped_bias = defaultdict(list)
    for b in blocks:
        key = tuple(b[k] for k in ("tile", "temperature", "family", "axis"))
        grouped_bias[key].append(b)
    bias = []
    for (tile, temp, family, axis), rows in sorted(grouped_bias.items()):

        def values(k, items=rows):
            return "|".join(str(x) for x in sorted({b[k] for b in items}))

        bias.append(
            dict(
                tile=tile,
                temp=temp,
                family=family,
                axis=axis,
                source_V=values("source_V"),
                body_V=values("body_V"),
                fixed_V=values("fixed_V"),
                start_V=values("start_V"),
                stop_V=values("stop_V"),
                step_mV=values("step_mV"),
                readings=values("points"),
                blocks=len(rows),
                points=sum(x["points"] for x in rows),
            )
        )
    write_csv(out / "bias.csv", bias)
    if not records:
        raise ValueError("no recognized devices")
    write_csv(out / "files.csv", files)
    write_csv(out / "devices.csv", records)
    write_csv(out / "families.csv", summarize_files(records))
    if blocks:
        write_csv(out / "sweeps.csv", blocks)
    save(
        out / "inventory.json",
        dict(
            checksums=NIST,
            readings=sum(r["points"] for r in blocks),
            paired_keys=len(grouped),
            files=len(files),
            roles=Counter(x["role"] for x in files),
            sweep_blocks=len(blocks),
            by_tile=Counter(x["tile"] for x in blocks),
            errors=errors,
        ),
    )
    if errors:
        raise ValueError(f"{len(errors)} unsupported DC records, inspect inventory.json")
    return grouped
