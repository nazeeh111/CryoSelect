"""Typed projection of MPW-5 Module Layout Coding.xlsx, FETModules A:M.

Read only the verified workbook's literal labels, numbers and pin markers.
Do not infer geometry from device current or another study.
"""

import io
import re
import zipfile
from xml.etree import ElementTree as ET

SECTIONS = {
    "nfet_01v8": (0, "nthin"),
    "pfet_01v8": (10, "pthin"),
    "nfet_01v8_lvt": (19, "nthin_lvt"),
    "pfet_01v8_lvt": (26, "pthin_lvt"),
    "nfet_03v3_nvt": (45, "nnative"),
    "nfet_g5v0d10v5": (31, None),
    "pfet_g5v0d10v5": (38, None),
}


def sheet_cells(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as xlsx:
        book = ET.fromstring(xlsx.read("xl/workbook.xml"))
        sheet = book.find(".//{*}sheet[@name='FETModules']")
        rel = next(value for key, value in sheet.items() if key.endswith("}id"))
        rels = ET.fromstring(xlsx.read("xl/_rels/workbook.xml.rels"))
        target = next(s.attrib["Target"] for s in rels if s.attrib["Id"] == rel)
        strings = ["".join(e.itertext()) for e in ET.fromstring(xlsx.read("xl/sharedStrings.xml"))]
        page = ET.fromstring(xlsx.read("xl/" + target))
        for row in page.findall(".//{*}row"):
            result = {}
            for cell in row.findall("{*}c"):
                key = cell.get("r").rstrip("0123456789")
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                if cell.find("{*}f") is not None:
                    raise ValueError("unexpected formula in pinned device map")
                kind = cell.get("t", "n")
                if kind == "s":
                    value = strings[int(value)].strip()
                elif kind == "n":
                    value = float(value)
                else:
                    raise ValueError("unexpected device map data type")
                result[key] = value
            yield int(row.get("r")), result


def layout(blob):
    locations = {}
    family = None
    for row, cells in sheet_cells(blob):
        a, b = cells.get("A"), cells.get("B")
        if str(b).startswith("sky130_fd_pr__"):
            family = b.split("__", 1)[1]
            offset, directory = SECTIONS[family]
            local = None
        elif str(a).startswith("Column"):
            num = re.search(r"\+\s*(\d+)", a)
            if (int(num[1]) if num else 0) != offset:
                raise ValueError(f"unexpected offset at row {row}")
        elif str(b).startswith("W=") and directory is not None:
            if a is not None:
                if int(a) != a:
                    raise ValueError("non-integral module")
                local = int(a)
            if local is None:
                raise ValueError(f"missing module at row {row}")
            # Pin 3 = column E. Each position uses adjacent S and D pins.
            source = next(ord(k) - ord("E") + 1 for k, v in cells.items() if v == "S")
            if not (
                1 <= source <= 8
                and cells.get(chr(ord("E") + source)) == "D"
                and cells["C"] == "B"
                and cells["D"] == "G"
            ):
                raise ValueError(f"bad pin map at {row}")
            site = f"{local + offset}_{source}"
            m = re.fullmatch(r"W=([\d.]+)/+L=([\d.]+)", b)
            if not m or site in locations:
                raise ValueError(f"invalid geometry or duplicate at {row}")
            locations[site] = dict(
                directory=directory, family=family, w_um=float(m[1]), l_um=float(m[2]), row=row
            )
    if len(locations) != 288:
        raise ValueError(f"expected 288 mapped positions, got {len(locations)}")
    return locations
