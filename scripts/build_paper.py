"""Bundle only submission files, extract into an empty directory and compile there."""

import argparse
import gzip
import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

PAPER = Path("paper")
FILES = ("main.tex", "ambiguity.pdf", "crossings.pdf")
SOURCE = PAPER / "arxiv-source.tar.gz"
PDF = PAPER / "measurement-planning.pdf"
EPOCH = 1797033600


def make_archive():
    source = io.BytesIO()
    with gzip.GzipFile(fileobj=source, mode="wb", mtime=0, filename="") as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name in FILES:
                raw = (PAPER / name).read_bytes()
                entry = tarfile.TarInfo(name)
                entry.mode = 0o644
                entry.mtime = EPOCH
                entry.size = len(raw)
                tar.addfile(entry, io.BytesIO(raw))
    return source.getvalue()


def unpack(archive, folder):
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        if tuple(tar.getnames()) != FILES:
            raise ValueError("source manifest mismatch")
        for item in tar:
            if not item.isfile() or item.size > 2_000_000:
                raise ValueError("unexpected submission member")
            payload = tar.extractfile(item).read()
            if payload != (PAPER / item.name).read_bytes():
                raise ValueError(f"source drift in {item.name}")
            (folder / item.name).write_bytes(payload)


def compile_bundle(archive, engine, bundle):
    base = Path(".work/paper-build")
    base.mkdir(exist_ok=True, parents=True)
    folder = Path(tempfile.mkdtemp(dir=base))
    unpack(archive, folder)
    if engine == "auto":
        engine = "pdflatex" if shutil.which("pdflatex") else "tectonic"
    if engine == "tectonic":
        cmd = ["tectonic", "--keep-logs"]
        if bundle:
            cmd += ["--only-cached", "-b", str(bundle.resolve())]
        cmd += ["main.tex"]
        runs = 1
    else:
        cmd = [engine, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
        runs = 3
    print("Compiling the extracted bundle with", engine, "in", folder, flush=True)
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(EPOCH), TZ="UTC")
    for i in range(runs):
        with (folder / f"run-{i}.txt").open("w") as log:
            subprocess.run(
                cmd,
                check=True,
                cwd=folder,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=360,
            )
    log = (folder / "main.log").read_text(errors="replace")
    lines = [
        line
        for line in log.splitlines()
        if re.search(
            r"Overfull \\[hv]box|undefined references|undefined citations|Missing character|multiply defined|^! |Rerun to get cross-references",
            line,
            re.I,
        )
    ]
    if lines:
        raise ValueError("unresolved TeX diagnostics\n" + "\n".join(lines))
    return (folder / "main.pdf").read_bytes()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", choices=("auto", "pdflatex", "tectonic"), default="auto")
    p.add_argument("--bundle", type=Path, help="optional local Tectonic resource directory")
    p.add_argument(
        "--check",
        action="store_true",
        help="verify and recompile the committed source without rewriting it",
    )
    p.add_argument("--render", type=Path, help="render every page to PNG with pdftoppm")
    opt = p.parse_args()
    if opt.check:
        archive = SOURCE.read_bytes()
        if not PDF.is_file() or not PDF.read_bytes().startswith(b"%PDF-"):
            raise ValueError("release PDF missing")
    else:
        archive = make_archive()
    pdf = compile_bundle(archive, opt.engine, opt.bundle)
    if not pdf.startswith(b"%PDF-") or b"%%EOF" not in pdf[-512:]:
        raise RuntimeError("invalid PDF")
    if not opt.check:
        SOURCE.write_bytes(archive)
        PDF.write_bytes(pdf)
    if opt.render:
        opt.render.mkdir(parents=True, exist_ok=True)
        target = opt.render / "p"
        subprocess.run(["pdftoppm", "-png", "-scale-to", "1150", str(PDF), str(target)], check=True)
    print("source SHA256", hashlib.sha256(archive).hexdigest())
    print("compiled SHA256", hashlib.sha256(pdf).hexdigest())
    if opt.check:
        print("matches archived PDF bytes", pdf == PDF.read_bytes(), "(engine and font dependent)")


if __name__ == "__main__":
    main()
