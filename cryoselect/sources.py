"""Pinned public inputs. Work on local containers and verify before parsing."""

import csv
import hashlib
import io
import json
import math
import re
import zipfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from .core import Spec
from .policy import extract_elr

NIST = {
    "2997_README_v4.txt": "41ce98d3030beef114dcc3889e9e3c059bc65d27f5ff3eff844081b0c781007e",
    "ETest Tile.zip": "b1c8374056cf9288d5e2ea2b63f50d22a3956fbc46f9dee3c89088b75e7c1383",
    "MPW-5 Test Tile.zip": "3a2cd00d40a059ade77b36afbeb45bc819e77ca80858668226809e3e932a03e3",
}
UTA = "UTA-Advanced-Detector-Technologies/Skywater-130nm-77K-Cryogenic-Models"
REV = "851edf82a17546a305cb54ca60dbb813879fad27"


def digest(data, git=False):
    if git:
        return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    return hashlib.sha256(data).hexdigest()


def verify(file, expected, git=False):
    data = file.read_bytes()
    if digest(data, git) != expected:
        raise ValueError(f"wrong digest for {file.name}")
    return data


def fetch_nist(directory, archive=None):
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in NIST.items():
        target = directory / name
        if target.exists():
            verify(target, expected)
            continue
        if archive is None:
            url = "https://data.nist.gov/od/ds/mds2-2997/" + quote(name)
            with urlopen(url, timeout=180) as response:
                data = response.read(55_000_000)
        else:
            # Read only the three allowlisted members, never extract paths
            # supplied by the NIST shopping-cart container.
            with zipfile.ZipFile(archive) as src:
                matches = [f for f in src.infolist() if Path(f.filename).name == name]
                if len(matches) != 1 or matches[0].file_size > 55_000_000:
                    raise ValueError(f"missing, duplicate or oversized NIST entry {name}")
                data = src.read(matches[0])
        if digest(data) != expected:
            raise ValueError(f"NIST download failed digest check for {name}")
        with target.open("xb") as stream:
            stream.write(data)


def uta_hashes(lock):
    result = {}
    for line in lock.read_text().splitlines():
        sha, path = line.split("  ")
        if (
            not re.fullmatch(r"cryo_data/[\w.]+/[\w.-]+\.csv", path)
            or ".." in path
            or not re.fullmatch("[a-f0-9]{40}", sha)
            or path in result
        ):
            raise ValueError("bad input lock")
        result[path] = sha
    if len(result) != 242:
        raise ValueError("incomplete input lock")
    return result


def fetch_uta(directory, lock, archive=None):
    expected = uta_hashes(lock)
    missing = []
    for path, sha in expected.items():
        if (directory / path).exists():
            verify(directory / path, sha, git=True)
        else:
            missing.append(path)
    if not missing:
        return
    if archive is None:
        url = f"https://codeload.github.com/{UTA}/zip/{REV}"
        with urlopen(url, timeout=180) as response:
            archive = io.BytesIO(response.read(25_000_000))
    with zipfile.ZipFile(archive) as src:
        prefix = UTA.split("/")[-1] + "-" + REV + "/"
        for path in missing:
            info = src.getinfo(prefix + path)
            if info.file_size > 50_000:
                raise ValueError("unexpected CSV size")
            raw = src.read(info)
            if digest(raw, git=True) != expected[path]:
                raise ValueError(f"wrong Git blob for {path}")
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            with (directory / path).open("xb") as stream:
                stream.write(raw)


def write_csv(path, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n")


def geometry(folder):
    m = re.fullmatch(r"([np])mos_FET_len_([\d.p]+)_wid_([\d.p]+)", folder)
    if not m:
        raise ValueError(f"unrecognized geometry {folder}")
    return m[1], float(m[3].replace("p", ".")), float(m[2].replace("p", "."))


def read_csv(content, polarity, file, *, stop_mv=1850, step_mv=10):
    """Check axis order and actual bias, even when a name looks right."""
    m = re.fullmatch(r"idv([dg])_V([gd])(-?[\dp.]+)\.csv", file)
    if not m or m[1] == m[2] or polarity not in ("n", "p"):
        raise ValueError("invalid curve name")
    sign = 1 if polarity == "n" else -1
    fixed = round(sign * 1000 * float(m[3].replace("p", ".")))
    rows = csv.reader(io.StringIO(content.decode("ascii")))
    if [v.strip() for v in next(rows, [])] != ["Vd_src", "Vg_src", "Id", "Ig"]:
        raise ValueError("unexpected header")
    readings = []
    for i, row in enumerate(rows):
        d, g, drain, gate = map(float, row)
        if not all(map(math.isfinite, (d, g, drain, gate))):
            raise ValueError("non-finite CSV")
        a, b = (d, g) if m[1] == "d" else (g, d)
        if abs(a * sign * 1000 - i * step_mv) > 1e-6 or abs(b * sign * 1000 - fixed) > 1e-6:
            raise ValueError(f"unexpected CSV grid at row {i + 2} of {file}")
        readings.append(sign * drain * 1e6)
    if (len(readings) - 1) * step_mv != stop_mv:
        raise ValueError("incomplete sweep")
    return m[1], fixed, readings


def inventory_uta(directory, lock, out):
    """Create separate acquisition and outcome summaries from orthogonal files."""
    hashes = uta_hashes(lock)
    expected = set(hashes)
    actual = {str(p.relative_to(directory)) for p in (directory / "cryo_data").rglob("*.csv")}
    if expected != actual:
        raise ValueError("missing or extra input curves")
    spec = Spec()
    devices, inventory, folds = {}, [], {}
    for name, sha in hashes.items():
        p = Path(name)
        folder = p.parent.name
        pol, w, length = geometry(folder)
        code = f"U{1 + len(devices):02d}"
        device = devices.setdefault(
            folder, dict(code=code, pol=pol, w=w, l=length, columns={}, rows={})
        )
        raw = verify(directory / name, sha, git=True)
        axis, mv, readings = read_csv(raw, pol, p.name)
        target = device["columns" if axis == "g" else "rows"]
        if mv in target:
            raise ValueError("duplicate fixed bias")
        target[mv] = readings
        inventory.append(
            dict(
                device=device["code"],
                source=name,
                family=pol + "fet_01v8_lvt",
                w_um=w,
                l_um=length,
                temp_K=77,
                axis="V" + axis,
                fixed_abs_mV=mv,
                start_abs_mV=0,
                stop_abs_mV=1850,
                step_mV=10,
                points=186,
                body_mV=0,
                role="acquisition" if axis == "g" else "sealed",
                blob_sha1=sha,
            )
        )
    # Publication includes only quantized sufficient statistics, not raw curves.
    acquisition, scoring = [], []
    for folder, dev in devices.items():
        pol, w, length = geometry(folder)
        cols = dev["columns"]
        rows = dev["rows"]
        if sorted(cols) != list(spec.drains) or sorted(rows) != [370, 740, 1110, 1480, 1850]:
            raise ValueError("unexpected 77 K sweep family")
        group = f"{pol}-{w:g}x{length:g}"
        folds[group] = folds.get(group, 0) + 1
        acquisition.append(
            dict(
                id=dev["code"],
                group=group,
                polarity=pol,
                study="UTA77",
                family=pol + "fet_01v8_lvt",
                temp_K=77,
                w_um=w,
                l_um=length,
                columns={
                    str(d): [round(col[g // 10], 1) for g in spec.gates] for d, col in cols.items()
                },
                points_per_sweep=186,
                elr=extract_elr(10, range(0, 1860, 10), cols[10]),
            )
        )
        # The entire IDVD family stays out of model selection and stopping.
        refs = [rows[g][d // 10] for g, d in zip(spec.gates, spec.compliance, strict=False)]
        capacity = min(x / wt for x, wt in zip(refs, spec.weights, strict=False))
        scoring.append(
            dict(
                id=dev["code"],
                reference_ua=round(capacity, 8),
                bottleneck=1 + min(range(len(refs)), key=lambda k: refs[k] / spec.weights[k]),
                n_sealed=len(rows),
                n_swept=sum(map(len, rows.values())),
            )
        )
    if len(devices) != 22 or len(folds) != 21:
        raise ValueError("folder/geometry count drift")
    write_csv(out / "uta_sweeps.csv", inventory)
    save(out / "uta_inputs.json", acquisition)
    save(out / "uta_scores.json", scoring)
    return devices
