#!/usr/bin/env python3
"""Independently check an InkProof positions receipt with the standard library.

Run python3 -I -S tools/check_positions.py RECORD.json [--crop GRAY8.raw].
The thresholds, digit count, point style and error budget are assumptions.
The optional crop binds the raw, row-major bytes. Page provenance and the
identities of the digit glyphs remain outside this check.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from itertools import accumulate
from operator import add
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def fields(value, names, where):
    require(type(value) is dict and value.keys() == set(names.split()), f"bad fields in {where}")


def binary(text, length, name):
    require(type(text) is str and len(text) == 4 * ((length + 2) // 3), f"bad {name} length")
    raw = base64.b64decode(text, validate=True)
    require(len(raw) == length and base64.b64encode(raw).decode() == text, f"noncanonical {name}")
    return raw


def zones(raw, width, ink, style):
    """Drop one percent of the ordered dark samples at either end."""
    ys = [i // width for i, level in enumerate(raw) if level <= ink]
    if not ys:
        return None
    skip = len(ys) // 100
    top, bottom = ys[skip], ys[-skip - 1] + 1
    h = bottom - top
    if h < 7:
        return None
    margin = h // 5
    limit = (2 * h + 2) // 3
    if style == "baseline":
        point = [top + 2 * h // 5, min(bottom + margin, len(raw) // width)]
    else:
        point = [max(0, top - margin), top + limit]
    return {
        "vertical_extent": [top, bottom],
        "body": [top + margin, bottom - margin],
        "point": point,
        "max_width": limit,
    }


def costs(raw, width, ink, paper, area, point):
    """Signed interval costs relative to painting the entire crop white.

    Inside the allowed rectangle, fill all certain and free dark opportunities.
    An empty column and an uncovered digit row can be repaired together at
    their intersection. Pair as many as possible, then repair each remaining
    deficit separately. For a point each column repair adds one ink sample.
    """
    height = len(raw) // width
    first, stop = area["point"] if point else (0, height)
    start, end = area["body"]
    cols = [raw[first * width + x : stop * width : width] for x in range(width)]
    dark = list(accumulate((sum(v <= ink for v in col) for col in cols), initial=0))
    possible = [sum(v < paper for v in col) for col in cols]
    total = list(accumulate(possible, initial=0))
    blank = list(accumulate((v == 0 for v in possible), initial=0))
    if not point:
        rows = [sum(1 << r for r in range(start, end) if col[r] < paper) for col in cols]

    # Each table entry lists costs in ascending order of the left cut.
    table = [[]]
    for right in range(1, width + 1):
        leftmost = max(0, right - area["max_width"]) if point else 0
        coverage = 0
        row = []
        for left in range(right - 1, leftmost - 1, -1):
            if point:
                deficit = 3 - (total[right] - total[left])
            else:
                coverage |= rows[left]
                deficit = end - start - coverage.bit_count()
            flips = max(blank[right] - blank[left], deficit)
            row.append(flips - (dark[right] - dark[left]))
        table.append(row[::-1])
    return table


def distances(raw, width, levels, area, digits):
    """Return the exact minimum for slots -1 through digits-1, in order.

    Extend each symbol string from left to right. F(s, x) uses at most the
    first x columns. Either column x-1 is blank, or the last run ends at x.
    For every left cut l, reserve column l-1 as a separator from the prefix.
    Only the empty prefix can start its successor at column zero.
    """
    ink, paper = levels
    base = sum(v <= ink for v in raw)
    digit = costs(raw, width, ink, paper, area, False)
    point = costs(raw, width, ink, paper, area, True)
    infinity = 1 << 40

    def extend(previous, table, length):
        first = 0 if length == 1 else 2 * length - 2
        before = [0] + previous
        current = [infinity] * (width + 1)
        for right in range(first + 1, width + 1):
            row = table[right]
            left = max(first, right - len(row))
            take = min(map(add, before[left:right], row[left - right :]))
            current[right] = min(current[right - 1], take)
        return current

    # Keep ordinary digit prefixes available to share across all point slots.
    prefixes = [[0] * (width + 1)]
    for length in range(1, digits + 1):
        prefixes.append(extend(prefixes[-1], digit, length))
    result = [base + prefixes[-1][-1] if width >= 2 * digits - 1 else None]
    for j in range(digits):
        if width < 2 * digits + 1:
            result.append(None)
            continue
        state = extend(prefixes[j], point, j + 1)
        for length in range(j + 2, digits + 2):
            state = extend(state, digit, length)
        result.append(base + state[-1])
    return result


def check_mask(trial, raw, width, levels, area, digits):
    """Check the witness directly, independently of the minimization."""
    packed = binary(trial["mask"], (len(raw) + 7) // 8, "mask")
    bits = "".join(f"{value:08b}" for value in packed)
    require("1" not in bits[len(raw) :], "mask padding")
    mask = bits[: len(raw)]
    ink, paper = levels
    paid = sum((v <= ink if m == "0" else v >= paper) for v, m in zip(raw, mask, strict=True))
    require(paid == trial["distance"], "wrong mask cost")
    occupied = "".join("1" if "1" in mask[x::width] else "0" for x in range(width))
    spans = [[a.start(), a.end()] for a in re.finditer("1+", occupied)]
    pos = trial["position"]
    require(len(spans) == digits + (pos != -1), "wrong number of runs")
    require(trial["spans"] == spans, "mask and spans disagree")
    for i, (left, right) in enumerate(spans):
        ys = [
            y for y in range(len(raw) // width) if "1" in mask[y * width + left : y * width + right]
        ]
        if i == pos:
            lo, hi = area["point"]
            require(lo <= min(ys) and max(ys) < hi, "point outside zone")
            require(right - left <= area["max_width"], "point too wide")
            require(
                sum(mask[y * width + left : y * width + right].count("1") for y in ys) >= 3,
                "point too small",
            )
        else:
            require(set(range(*area["body"])).issubset(ys), "missing digit row")


def check_separation(proof, raw, width, levels, area, digits, budget, position):
    """Validate the sparse evidence solely against the original samples."""
    fields(proof, "anchors barriers observations", "separation")
    require(position is not None and position >= 0, "separation needs a unique point")
    ink, paper = levels
    height = len(raw) // width
    k = budget + 1
    require(proof["observations"] == k * (digits * height + digits + 1), "wrong size")
    groups, gaps = proof["anchors"], proof["barriers"]
    require(array(groups, digits + 1) and array(gaps, digits), "wrong separation counts")
    a, b = area["point"]
    previous = -1
    for i, group in enumerate(groups):
        require(array(group, k), "anchor count")
        seen = set()
        for xy in group:
            require(array(xy, 2), "anchor coordinates")
            x, y = xy
            require(
                integer(x, previous + 1, width - 1) and integer(y, 0, height - 1), "anchor location"
            )
            require(raw[y * width + x] <= ink, "anchor must be certain ink")
            if i not in (position, digits):
                require(not a <= y < b, "anchor does not exclude a point")
            seen.add((x, y))
        require(len(seen) == k, "duplicate anchor")
        if i < digits:
            left = max(x for x, y in seen) + 1
            gap = gaps[i]
            require(
                array(gap, k) and all(integer(x, left, width - 1) for x in gap), "barrier location"
            )
            require(len(set(gap)) == k, "duplicate barrier")
            require(all(min(raw[x::width]) >= paper for x in gap), "barrier must be certain paper")
            previous = max(gap)


def array(value, length):
    return type(value) is list and len(value) == length


def check_origin(origin, width, height):
    # Only self-consistency can be checked without the original page.
    fields(origin, "box dpi page page_sha256 file_sha256", "origin")
    box = origin["box"]
    require(array(box, 4) and all(type(x) is int and x >= 0 for x in box), "bad box")
    require([box[2] - box[0], box[3] - box[1]] == [width, height], "wrong box dimensions")
    for key in ("page", "dpi"):
        require(type(origin[key]) is int and origin[key] > 0, f"bad {key}")
    for key in ("file_sha256", "page_sha256"):
        require(
            type(origin[key]) is str and re.fullmatch("[0-9a-f]{64}", origin[key]), f"bad {key}"
        )


def strict_types(value):
    # In Python True == 1 == 1.0. No boolean or floating point values occur in v1.
    if type(value) is dict:
        for child in value.values():
            strict_types(child)
    elif type(value) is list:
        for child in value:
            strict_types(child)
    else:
        require(value is None or type(value) in (int, str), "invalid value type")


def check(record, crop=None):
    """Raise ValueError on disagreement. Return the independently computed costs."""
    strict_types(record)
    require(type(record) is dict and record.get("schema") == "inkproof.positions/1", "bad schema")
    names = "schema size source sha256 digits levels style budget status position compatible reason trials"
    if "origin" in record:
        names += " origin"
    if record.get("reason") != "short":
        names += " zones uncertain"
        if "separation" in record:
            names += " separation"
    require(record.get("levels") is not None, "cannot check a receipt without fixed thresholds")
    fields(record, names, "receipt")

    require(array(record["size"], 2), "bad dimensions")
    width, height = record["size"]
    require(
        integer(width, 1, 512) and integer(height, 1, 160) and width * height <= 32768, "bad size"
    )
    if "origin" in record:
        check_origin(record["origin"], width, height)
    raw = binary(record["source"], width * height, "source")
    require(hashlib.sha256(raw).hexdigest() == record["sha256"], "source digest mismatch")
    require(crop is None or raw == crop, "crop bytes differ")

    digits, budget, style = record["digits"], record["budget"], record["style"]
    require(integer(digits, 1, 20) and integer(budget, 0, 32768), "invalid digits or budget")
    require(style in ("raised", "baseline"), "invalid style")
    levels = record["levels"]
    require(array(levels, 2) and all(integer(v, 0, 255) for v in levels), "invalid levels")
    ink, paper = levels
    require(ink < paper, "overlapping levels")

    area = zones(raw, width, ink, style)
    if area is None:
        require(record["reason"] == "short" and record["status"] == "abstain", "short extent")
        require(
            record["position"] is None and record["trials"] == record["compatible"] == [],
            "short receipt must contain no trials or position",
        )
        return []
    require(record.get("zones") == area, "incorrect zones")
    require(record["uncertain"] == sum(ink < v < paper for v in raw), "wrong uncertainty count")
    require(array(record["trials"], digits + 1), "missing or extra trial")
    minima = distances(raw, width, levels, area, digits)
    compatible = []
    for j, value in enumerate(minima, start=-1):
        trial = record["trials"][j + 1]
        label = f"trial {j}"
        names = "position distance spans" + (" mask" if value is not None else "")
        fields(trial, names, label)
        require(trial["position"] == j, f"expected {label}")
        require(trial["distance"] == value, f"{label} minimum must be {value}")
        if value is None:
            require(trial["spans"] == [], f"impossible {label} has spans")
        else:
            check_mask(trial, raw, width, levels, area, digits)
            if value <= budget:
                compatible.append(j)

    require(record["compatible"] == compatible, "wrong compatible set")
    position = compatible[0] if len(compatible) == 1 else None
    status = "unique" if position is not None else "abstain"
    reason = "ambiguous" if compatible else "outside_model"
    if position is not None:
        reason = "only_compatible_position"
    require(record["status"] == status and record["position"] == position, "wrong decision")
    require(record["reason"] == reason, "wrong reason")
    if "separation" in record:
        check_separation(record["separation"], raw, width, levels, area, digits, budget, position)
    return minima


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--crop", type=Path, help="independently obtained row-major gray8 bytes")
    args = parser.parse_args()
    try:
        record = json.loads(
            args.receipt.read_text(encoding="utf-8"), object_pairs_hook=unique_fields
        )
        raw = args.crop.read_bytes() if args.crop else None
        minima = check(record, raw)
    except (OSError, RecursionError, ValueError) as exc:
        parser.exit(1, f"Invalid receipt: {exc}\n")
    print(
        json.dumps(
            {
                "status": record["status"],
                "position": record["position"],
                "compatible": record["compatible"],
                "distances": minima,
                "levels": record["levels"],
                "crop_matched": raw is not None,
                "separation_checked": "separation" in record,
            }
        )
    )


if __name__ == "__main__":
    main()
