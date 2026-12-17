"""Read source labels and prepare examples. No verifier or baselines here."""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree

import pypdfium2 as pdf

HERE = Path(__file__).resolve().parent
SOURCES = "bbda5befef0577fdc3a28a2452cc3e346ba02053bb7be94c164a49c4091491a9"
SCALE = 3
NUMBER = r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?%?"
NUMERIC = re.compile(rf"(?:[+−-]?{NUMBER}|\({NUMBER}\))")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def source_files(directory, fetch):
    raw = (HERE / "sources.json").read_bytes()
    if sha(raw) != SOURCES:
        raise ValueError("The ICDAR source manifest has changed")
    manifest = json.loads(raw)
    if fetch:
        directory.mkdir(parents=True, exist_ok=True)
    for name, expected in manifest["sha256"].items():
        target = directory / name
        if not target.exists() and fetch:
            with urlopen(manifest["base"] + name, timeout=60) as stream:
                body = stream.read(1 << 20)
            if sha(body) != expected:
                raise ValueError(f"Unexpected download for {name}")
            with target.open("xb") as handle:
                handle.write(body)
        if sha(target.read_bytes()) != expected:
            raise ValueError(f"Unexpected file contents for {name}")
    return sorted(directory / n for n in manifest["sha256"] if n.endswith(".pdf"))


def canonical(text):
    return "".join(unicodedata.normalize("NFKC", text).split()).replace("−", "-")


@dataclass
class Region:
    path: Path
    key: str
    page: int
    boxes: dict
    crosses: list


def prepare_region(path, key, element, page):
    """Map XML cells to the unrotated page. Keep the XML indices for selection only."""
    width, height = page.get_size()
    if page.get_rotation() or page.get_bbox() != (0, 0, width, height):
        raise ValueError(f"Unexpected PDF frame for {key}")
    pn = int(element.attrib["page"])
    cells = element.findall("cell")
    info = {"page": pn, "cells": len(cells)}
    dr, dc = int(element.get("row-increment", 0)), int(element.get("col-increment", 0))
    records = []
    occupied = set()
    try:
        for cell in cells:
            r, c = int(cell.attrib["start-row"]), int(cell.attrib["start-col"])
            r2, c2 = int(cell.get("end-row", r)), int(cell.get("end-col", c))
            slots = {(i, j) for i in range(r, r2 + 1) for j in range(c, c2 + 1)}
            if not slots or occupied & slots or min(r + dr, c + dc) < 0:
                raise ValueError("invalid address or overlapping spans")
            occupied.update(slots)
            box = cell.find("bounding-box")
            coordinates = [box.attrib[k] for k in ("x1", "y1", "x2", "y2")]
            if not all(v.isdecimal() for v in coordinates):
                raise ValueError(f"noninteger PDF rectangle {coordinates}")
            x0, y0, x1, y1 = map(int, coordinates)
            if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                raise ValueError(f"invalid PDF rectangle {(x0, y0, x1, y1)}")
            records.append(((r, c), len(slots), (x0, y0, x1, y1), cell.findtext("content", "")))
    except (KeyError, ValueError) as error:
        info["invalid_region"] = f"cell {len(records) + 1}: {error}"
        return info, None
    counts = Counter()
    boxes, values, ids = {}, {}, {}
    agrees = set()
    textpage = page.get_textpage()
    try:
        for index, (rc, span, box, text) in enumerate(records, 1):
            token = sha(f"{key}/{index}".encode())
            x0, y0, x1, y1 = box
            boxes[token] = (
                SCALE * x0,
                math.floor(SCALE * (height - y1)),
                SCALE * x1,
                math.ceil(SCALE * (height - y0)),
            )
            if span > 1:
                counts["spanning"] += 1
            elif not NUMERIC.fullmatch(text.strip()):
                counts["outside_numeric_grammar"] += 1
            else:
                values[rc] = canonical(text)
                ids[rc] = token
                if canonical(textpage.get_text_bounded(*box)) == values[rc]:
                    agrees.add(rc)
    finally:
        textpage.close()

    crosses = []
    for (r, c), value in values.items():
        cross = ((r, c), (r, c - 1), (r - 1, c), (r, c + 1), (r + 1, c))
        if sum(ch.isdigit() for ch in value) < 3:
            counts["short_center"] += 1
        elif not all(rc in values for rc in cross):
            counts["missing_numeric_neighbor"] += 1
        elif value in (values[cross[3]], values[cross[4]]):
            counts["repeated_text"] += 1
        elif not all(rc in agrees for rc in cross):
            counts["pdf_text_mismatch"] += 1
        else:
            crosses.append(tuple(ids[rc] for rc in cross))
    crosses.sort()
    if sum(counts.values()) + len(crosses) != len(cells):
        raise RuntimeError("Incomplete eligibility accounting")
    info.update(
        excluded=dict(counts),
        numeric=len(values),
        matching_numeric=len(agrees),
        eligible=len(crosses),
        claims_sha256=sha(encode(crosses)),
        omission_id=crosses[0][0] if crosses else None,
    )
    return info, Region(path, key, pn, boxes, crosses)


def prepare(directory, fetch=False):
    """Hash every input and reconstruct all selection decisions before any scoring."""
    paths = source_files(directory, fetch)
    regions, entries, counts = [], {}, Counter()
    counts["excerpts"] = len(paths)
    for path in paths:
        root = ElementTree.parse(path.with_name(f"{path.stem}-str.xml"))
        tables = root.findall("table")
        counts["tables"] += len(tables)
        with pdf.PdfDocument(path) as document:
            for ti, table in enumerate(tables, 1):
                for ri, element in enumerate(table.findall("region"), 1):
                    key = f"{path.stem}/{ti}/{ri}"
                    page = document[int(element.attrib["page"]) - 1]
                    try:
                        info, record = prepare_region(path, key, element, page)
                    finally:
                        page.close()
                    entries[key] = info
                    counts["regions"] += 1
                    counts["cells"] += info["cells"]
                    if record is None:
                        counts["invalid_regions"] += 1
                        counts["invalid_region_cells"] += info["cells"]
                        continue
                    if record.crosses:
                        regions.append(record)
                    counts.update(info["excluded"])
                    for name in ("numeric", "matching_numeric", "eligible"):
                        counts[name] += info[name]
    counts.update(
        eligible_regions=len(regions),
        eligible_tables=len({r.key.rsplit("/", 1)[0] for r in regions}),
        eligible_excerpts=len({r.path for r in regions}),
    )
    return {"counts": dict(counts), "regions": entries}, regions
