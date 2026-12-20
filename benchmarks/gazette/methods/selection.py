"""Prospective sample selection. Only the labels in the external XML are read here."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import hmac
import re
from statistics import median_low
import xml.etree.ElementTree as ET

PILOT = "1914_145_0673"
LABEL = re.compile(r"[0-9]+(?:[,.\u00b7][0-9]+)?")
CAP = 300


def code(seed, domain, value):
    return hmac.new(seed, f"{domain}|{value}".encode("utf-8"), "sha256").hexdigest()[:32]


def bounds(node):
    """PAGE polygon extrema. These extrema are used as landmarks, never as crop edges."""
    el = node.find("{*}Coords")
    if el is None:
        return None
    try:
        pts = [list(map(int, p.split(","))) for p in el.get("points", "").split()]
    except ValueError:
        return None
    if len(pts) < 3 or any(len(p) != 2 for p in pts):
        return None
    x, y = zip(*pts)
    return [min(x), min(y), max(x), max(y)]


def aperture(line, page_scale, n):
    # A common native-pixel rectangle for each (scan, number of digits).
    # Its centre uses the publisher's line polygon only. No adjustment per candidate.
    w = ((69 * n + 50) * page_scale + 99) // 100 + 2
    h = (110 * page_scale + 99) // 100 + 2
    x = (line[0] + line[2]) // 2 - w // 2
    y = (line[1] + line[3]) // 2 - h // 2
    return [x, y, x + w, y + h]


def positions(scan, xml, seed):
    if int(scan[:4]) >= 1926 or scan == PILOT:
        raise ValueError("Excluded scan supplied")
    root = ET.fromstring(xml)
    page = root.find("{*}Page")
    if page is None:
        raise ValueError("PAGE file lacks a page")
    W, H = int(page.get("imageWidth")), int(page.get("imageHeight"))
    # All table lines, including all text and headers, contribute to the common scale.
    sizes = []
    for line in page.findall(".//{*}TableCell/{*}TextLine"):
        bb = bounds(line)
        if bb is not None and bb[3] > bb[1]:
            sizes.append(bb[3] - bb[1])
    scale = median_low(sizes) if sizes else None
    filename = page.get("imageFilename", "")
    info = {"scan": scan, "shape": [W, H], "scale": scale, "lines": len(sizes),
            "image_filename": filename, "xml_sha256": sha256(xml).hexdigest()}
    entries = []
    tables = page.findall(".//{*}TableRegion")
    info["tables"] = len(tables)
    for ti, table in enumerate(tables):
        for ci, c in enumerate(table.findall("{*}TableCell")):
            key = f"{scan}/{ti}/{ci}"
            row = dict(key=key, scan=scan, table=ti, cell=ci,
                       row=c.get("row"), column=c.get("col"), xml_id=c.get("id"))
            entries.append(row)
            lines = c.findall("{*}TextLine")
            if len(lines) != 1:
                row["reason"] = "no_line" if not lines else "multiple_lines"
                continue
            words = lines[0].findall("{*}TextEquiv/{*}Unicode")
            if len(words) != 1:
                row["reason"] = "no_unique_text"
                continue
            s = words[0].text or ""
            if not LABEL.fullmatch(s):
                row["reason"] = "not_standalone"
                continue
            digits = "".join(x for x in s if "0" <= x <= "9")
            n = len(digits)
            if not 2 <= n <= 6:
                row["reason"] = "digit_count"
                continue
            mark = next((i for i, x in enumerate(s) if x not in "0123456789"), 0)
            row.update(id=code(seed, "id", key), label=s, digits=digits,
                       n_digits=n, mark=mark, symbol=s[mark] if mark else "")
            line = bounds(lines[0])
            row.update(line_extrema=line, cell_extrema=bounds(c))
            if filename != scan + ".jpg":
                row["reason"] = "filename_mismatch"
                continue
            if (not line or not scale or line[0] >= line[2] or line[1] >= line[3]
                    or not (0 <= line[0] < line[2] <= W and 0 <= line[1] < line[3] <= H)):
                row["reason"] = "bad_geometry"
                continue
            b = aperture(line, scale, n)
            row["box"] = b
            if not (0 <= b[0] < b[2] <= W and 0 <= b[1] < b[3] <= H):
                row["reason"] = "edge"
                continue
            row["reason"] = "eligible"
    if len(entries) != len(page.findall(".//{*}TableCell")):
        raise ValueError("Unexpected table nesting")
    info["cells"] = len(entries)
    return info, entries


def select(rows, seed):
    """At most CAP examples per presence arm. Operates on entries, assigning reasons."""
    selected = []
    remaining = {r["key"]: r for r in rows if r["reason"] == "eligible"}
    if len(remaining) != sum(r["reason"] == "eligible" for r in rows):
        raise ValueError("Duplicate position")

    def key(r):
        return code(seed, "priority", r["key"])

    def round_robin(groups, domain):
        active = sorted(groups, key=lambda x: code(seed, domain, repr(x)))
        n = 0
        while active:
            for group in active:
                yield groups[group][n]
            n += 1
            active = [g for g in active if len(groups[g]) > n]

    stages = [
        ("scan_digits", lambda r: (r["scan"], r["digits"])),
        ("scan_length", lambda r: (r["scan"], r["n_digits"])),
        ("global_digits", lambda r: (r["digits"],)),
        ("global_length", lambda r: (r["n_digits"],)),
    ]
    for stage, group_key in stages:
        buckets = defaultdict(lambda: ([], []))
        for r in sorted(remaining.values(), key=key):
            buckets[group_key(r)][int(bool(r["mark"]))].append(r)
        pairs = {g: list(zip(a, b)) for g, (a, b) in buckets.items() if a and b}
        for a, b in round_robin(pairs, stage):
            if len(selected) >= 2 * CAP:
                break
            pair_id = code(seed, "pair", a["key"] + "/" + b["key"])
            for r in (a, b):
                r.update(reason="drawn", draw=stage, pair_id=pair_id)
                selected.append(remaining.pop(r["key"]))

    for presence in (False, True):
        missing = CAP - sum(bool(r["mark"]) == presence for r in selected)
        buckets = defaultdict(list)
        for r in sorted(remaining.values(), key=key):
            if bool(r["mark"]) == presence:
                buckets[(r["scan"], r["n_digits"])].append(r)
        for r in round_robin(buckets, "unpaired"):
            if not missing:
                break
            r.update(reason="drawn", draw="unpaired", pair_id=None)
            selected.append(remaining.pop(r["key"]))
            missing -= 1
    for r in remaining.values():
        r["reason"] = "cap"
    selected.sort(key=lambda r: code(seed, "review", r["key"]))
    for i, row in enumerate(selected):
        row.update(sheet=1 + i // 30, slot=1 + i % 30)
    if len({r["id"] for r in selected}) != len(selected):
        raise ValueError("Duplicate ID")
    return selected
