"""Reader for the DC IC-CAP subset used by the SKY130 tiles.

Column order is data-dependent. Preserve the signed source, body and sweep
direction. Unsupported records are errors, never silently treated as zero.
"""

import math
import re
from dataclasses import dataclass


def scalar(x):
    y = float(x)
    if not math.isfinite(y):
        raise ValueError("non-finite value in IC-CAP data")
    return y


def mv(x):
    y = 1000 * x
    if abs(y - round(y)) > 1e-4:
        raise ValueError("voltage not on an integer mV grid")
    return round(y)


@dataclass(frozen=True)
class Sweep:
    axis: str
    voltage: tuple
    current: tuple
    fixed: float
    source: float
    body: float
    block: int

    def summary(self):
        v = self.voltage
        steps = {round((b - a) * 1000, 8) for a, b in zip(v, v[1:], strict=False)}
        return dict(
            block=self.block,
            axis=self.axis,
            fixed_V=self.fixed,
            source_V=self.source,
            body_V=self.body,
            start_V=v[0],
            stop_V=v[-1],
            step_mV=next(iter(steps)) if len(steps) == 1 else "irregular",
            points=len(v),
        )

    def magnitude(self, polarity):
        if polarity not in ("n", "p"):
            raise ValueError("expected n or p")
        s = 1 if polarity == "n" else -1
        fixed = mv(s * (self.fixed - self.source))
        grid = [mv(s * (v - self.source)) for v in self.voltage]
        if fixed < 0 or min(grid) < 0 or any(a >= b for a, b in zip(grid, grid[1:], strict=False)):
            raise ValueError("unexpected quadrant or reverse/duplicate bias")
        return fixed, dict(zip(grid, [x * s * 1e6 for x in self.current], strict=False))


def parse_mdm(data):
    text = data.decode("latin-1").replace("\r", "\n")
    matches = re.findall(r"(?im)^\s*BEGIN_DB\s*$(.*?)^\s*END_DB\s*$", text, re.S)
    if not matches or len(matches) != text.upper().count("BEGIN_DB"):
        raise ValueError("truncated or missing IC-CAP blocks")
    for n, chunk in enumerate(matches, 1):
        variables = {}
        header = None
        rows = []
        for line in chunk.strip().splitlines():
            line = line.strip()
            if not line or line.startswith("!"):
                continue
            fields = line.upper().split()
            if fields[0] == "ICCAP_VAR":
                if len(fields) < 3 or fields[1] in variables:
                    raise ValueError("duplicate or incomplete fixed bias")
                variables[fields[1]] = scalar(fields[2])
            elif line.startswith("#"):
                if header is not None:
                    raise ValueError("multiple data headers")
                header = line[1:].upper().split()
            else:
                if header is None or len(fields) != len(header):
                    raise ValueError("unlabelled or ragged data")
                rows.append(fields)
        if not header or len(rows) < 2 or header.count("ID") != 1:
            raise ValueError("missing drain current or empty block")
        axis = header[0]
        if axis not in ("VG", "VD"):
            raise ValueError("unsupported voltage axis " + axis)
        fixed = "VD" if axis == "VG" else "VG"
        if not all(k in variables for k in ("VS", "VB", fixed)):
            raise ValueError("incomplete source/body/fixed metadata")
        column = header.index("ID")
        yield Sweep(
            axis,
            tuple(scalar(r[0]) for r in rows),
            tuple(scalar(r[column]) for r in rows),
            variables[fixed],
            variables["VS"],
            variables["VB"],
            n,
        )
