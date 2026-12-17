"""Import localized claims. Coordinates are top-left, integer, half-open."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np

from .segments import _spans

MAX_WORDS = 4000
MAX_TEXT = 128
MAX_INPUT = 8 * 1024**2
MAX_ALTS = 16


def from_tsv(tsv: str) -> dict:
    """Import Tesseract TSV, preserving word order and original page numbers."""
    pages = {}
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    required = {"page_num", "left", "top", "width", "height", "text", "level"}
    if not required <= set(reader.fieldnames or ()):
        raise ValueError("Expected Tesseract TSV with page, level, word boxes and text")
    for row in reader:
        page = int(row["page_num"])
        record = pages.setdefault(page, {"page": page, "words": []})
        if row["level"] == "1":
            record["size"] = [int(row["width"]), int(row["height"])]
        if row["level"] != "5" or not row.get("text", "").strip():
            continue
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        record["words"].append(
            {
                "id": f"tsv-{len(record['words']) + 1}",
                "text": row["text"],
                "box": [x, y, x + w, y + h],
            }
        )
    return {"pages": list(pages.values())}


def from_alto(xml: str):
    """ALTO String/HPOS/VPOS rectangles in page units, with no external entities."""
    from xml.etree import ElementTree as ET

    if re.search(r"<!\s*(DOCTYPE|ENTITY)", xml, re.I):
        raise ValueError("DTD and entities are not supported")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise ValueError("Malformed ALTO XML") from e
    pages = []
    for p in root.findall(".//{*}Page"):
        words = []
        for el in p.findall(".//{*}String"):
            x, y, w, h = (float(el.attrib[k]) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
            words.append(
                {
                    "id": el.get("ID", f"alto-{len(words) + 1}"),
                    "text": el.get("CONTENT", ""),
                    "box": [x, y, x + w, y + h],
                }
            )
        pages.append(
            {
                "page": len(pages) + 1,
                "size": [float(p.attrib["WIDTH"]), float(p.attrib["HEIGHT"])],
                "words": words,
            }
        )
    if not pages:
        raise ValueError("No ALTO Page elements found")
    return {"pages": pages}


def parse_claims(data: str, kind: str = "auto"):
    if len(data.encode("utf8")) > MAX_INPUT:
        raise ValueError("Claim file exceeds 8 MiB")
    data = data.lstrip("\ufeff")
    if kind == "auto":
        s = data.lstrip()
        if s.startswith(("{", "[")):
            kind = "json"
        elif s.startswith("level\tpage_num"):
            kind = "tsv"
        elif s.startswith(("<?xml", "<alto", "<ALTO")):
            kind = "alto"
        else:
            kind = "txt"
    if kind == "json":
        return json.loads(data)
    if kind == "tsv":
        return from_tsv(data)
    if kind in {"xml", "alto"}:
        return from_alto(data)
    if kind == "txt":
        return data
    raise ValueError("Supported claim files are JSON, TSV, ALTO XML and plain UTF-8 text")


def read_claims(path):
    p = Path(path)
    if p.stat().st_size > MAX_INPUT:
        raise ValueError("Claim file exceeds 8 MiB")
    return parse_claims(p.read_text(encoding="utf-8-sig"), p.suffix.lstrip(".").lower() or "auto")


def _regions(gray):
    """Projection-based fallback for uncropped, upright single-column text."""
    if gray.size < 8 or gray.max() == gray.min():
        return []
    level, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    foreground = mask > 0
    # Mask long table rules. For a single tightly cropped field avoid
    # removing legitimate long strokes.
    if min(mask.shape) > 70:
        foreground[foreground.mean(1) > 0.85] = False
        foreground[:, foreground.mean(0) > 0.85] = False
    spans = _spans(foreground.sum(1) >= max(1, gray.shape[1] // 1500))
    rows = []
    for t, b in spans:
        if b - t <= 1:
            continue
        if rows and t - rows[-1][1] <= max(1, 0.12 * (b - t)):
            rows[-1] = (rows[-1][0], b)
        else:
            rows.append((t, b))
    lines = []
    for t, b in rows:
        row = foreground[t:b]
        h = b - t
        xs = _spans(row.any(0))
        parts = []
        for x_left, r in xs:
            if parts and x_left - parts[-1][1] < max(3, h * 0.28):
                parts[-1] = (parts[-1][0], r)
            else:
                parts.append((x_left, r))
        if parts:
            lines.append([(x_left, t, r, b) for x_left, r in parts])
    return lines


def locate(gray: np.ndarray, text: str):
    """Give plain text provisional locations, without silently deleting lines."""
    if len(text) > 120000:
        raise ValueError("Use per-page word boxes for long transcriptions")
    rows = _regions(gray)
    lines = [s.split() for s in text.splitlines() if s.split()]
    h, w = gray.shape
    if sum(map(len, lines)) > MAX_WORDS:
        raise ValueError("Too many fields")
    if len(lines) != len(rows):
        if len(lines) == 1 and len(lines[0]) == 1 and len(rows) <= 1:
            rows = [[(0, 0, w, h)]]
        else:
            raise ValueError(
                f"Found {len(rows)} ink lines for {len(lines)} text lines. Supply word boxes or crop to one line."
            )
    words = []
    for line, parts in zip(lines, rows, strict=True):
        if len(parts) != len(line):
            # A single field may include interior spaces. Ambiguous assignments
            # of several words are unsafe, even if their total width matches.
            if len(line) != 1:
                raise ValueError(
                    f"Found {len(parts)} regions for {len(line)} words. Use boxed JSON, TSV or ALTO for this page."
                )
            parts = [(parts[0][0], parts[0][1], parts[-1][2], parts[-1][3])]
        for word, (x, y, r, b) in zip(line, parts, strict=True):
            pad = max(1, round((b - y) * 0.14))
            words.append(
                {
                    "id": f"word-{len(words) + 1}",
                    "text": word,
                    "box": [max(0, x - pad), max(0, y - pad), min(w, r + pad), min(h, b + pad)],
                }
            )
    return {"words": words, "localization": "estimated"}


def _literal(value):
    if (
        not isinstance(value, str)
        or len(value) > MAX_TEXT
        or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValueError(
            "Word values must be literal single-line strings of at most 128 characters"
        )
    return value


def normalize_page(page, record):
    """Validate and rescale coordinates before looking at any claimed crop."""
    if not isinstance(record, dict):
        raise ValueError("Expected a page object")
    h, w = page.gray.shape
    dims = record.get("size", [w, h])
    if (
        not isinstance(dims, (list, tuple))
        or len(dims) != 2
        or not all(type(x) in {int, float} and math.isfinite(x) and 0 < x <= 10**8 for x in dims)
    ):
        raise ValueError("Invalid input page size")
    words = record.get("words")
    if not isinstance(words, list) or len(words) > MAX_WORDS:
        raise ValueError("Expected a list of up to 4,000 words per page")
    seen = set()
    out = []
    area = 0
    for i, word in enumerate(words):
        if not isinstance(word, dict):
            raise ValueError("Each word must be an object")
        key = _literal(word.get("id", f"w{i + 1}"))
        if not key.strip() or key in seen:
            raise ValueError(f"Empty or repeated word ID {key!r}")
        seen.add(key)
        box = word.get("box")
        if (
            not isinstance(box, (tuple, list))
            or len(box) != 4
            or not all(type(v) in {int, float} and math.isfinite(v) for v in box)
        ):
            raise ValueError(f"Invalid box for {key!r}")
        if not 0 <= box[0] < box[2] <= dims[0] or not 0 <= box[1] < box[3] <= dims[1]:
            raise ValueError(f"Box for {key!r} is outside the supplied page")
        x, y, r, b = result = [
            (math.floor if j < 2 else math.ceil)(v * (w, h)[j % 2] / dims[j % 2])
            for j, v in enumerate(box)
        ]
        if x >= r or y >= b or (r - x) * (b - y) > 1_000_000:
            raise ValueError(f"Split oversized or empty region {key!r} into word boxes")
        area += (r - x) * (b - y)
        if area > 40_000_000:
            raise ValueError("Too many overlapping inputs")
        text = _literal(word.get("text"))
        alts = word.get("alternatives", [])
        if not isinstance(alts, list) or len(alts) > MAX_ALTS:
            raise ValueError("Use up to 16 competing readings per field")
        mode = word.get("mode", "auto")
        if mode not in ("auto", "number", "text", "region"):
            raise ValueError("Unknown field mode")
        clean = {
            "id": key,
            "box": result,
            "text": text,
            "mode": mode,
            "alternatives": list(dict.fromkeys(_literal(a) for a in alts if a != text)),
        }
        if "label" in word:
            clean["label"] = _literal(word["label"])
        out.append(clean)
    rel = record.get("relations", [])
    if (
        not isinstance(rel, list)
        or len(rel) > MAX_WORDS
        or any(not isinstance(r, dict) for r in rel)
    ):
        raise ValueError("Expected a list of relation objects")
    if len(out) == 0 and not record.get("coverage"):
        raise ValueError("No text claims. Supply a transcription or request coverage.")
    if type(record.get("coverage", False)) is not bool:
        raise ValueError("coverage must be true or false")
    return {
        "page": page.index,
        "words": out,
        "size": [w, h],
        "relations": rel,
        "coverage": record.get("coverage", False),
        "localization": record.get("localization", "supplied"),
    }
