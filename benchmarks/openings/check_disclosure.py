"""Verify sparse paper evidence without external packages.

By itself this checks the claimed lower bound on edits, assuming the stated
fixed seeds. The full source crop permits a separate minimum-disclosure proof.
The optional opening binds these assumptions to a previously checked receipt.
"""

import argparse
import json
import re
from base64 import b64decode, b64encode
from hashlib import sha256
from heapq import heappop, heappush
from pathlib import Path

LINKS = "box glyphs labels paper dark source_sha256 thresholds seeds k".split()
KEYS = set(LINKS + ["schema", "paths", "samples", "prices"])


def need(ok, why):
    if not ok:
        raise ValueError(why)


def ints(a, n):
    return type(a) is list and len(a) == n and all(type(i) is int for i in a)


def decode(raw, n):
    need(type(raw) is str and len(raw) == 4 * ((n + 2) // 3), "Wrong byte count")
    data = b64decode(raw, validate=True)
    need(len(data) == n and b64encode(data).decode("ascii") == raw, "Invalid sample bytes")
    return data


def distance(cost, starts, w, h):
    """Least price of a path exiting from any fixed anchor, charging no anchor."""
    best = {i: 0 for i in starts}
    todo = []
    for i in starts:
        heappush(todo, (0, i))
    while todo:
        d, i = heappop(todo)
        if best[i] != d:
            continue
        y, x = divmod(i, w)
        if x in (0, w - 1) or y in (0, h - 1):
            return d
        for j in (i - 1, i + 1, i - w, i + w):
            if j not in cost:
                continue
            price = d + cost[j]
            if j not in best or price < best[j]:
                best[j] = price
                heappush(todo, (price, j))
    raise ValueError("No eligible exit")


def verify(d, *, crop=None, opening=None):
    need(
        type(d) is dict and d.keys() == KEYS and d["schema"] == "inkproof.disclosure/1",
        "Unsupported disclosure",
    )
    need(ints(d["box"], 4), "Invalid box")
    x0, y0, x1, y1 = d["box"]
    w, h = x1 - x0, y1 - y0
    n = w * h
    need(
        x0 >= 0 and y0 >= 0 and min(w, h) >= 3 and max(w, h) <= 256 and n <= 16384,
        "Invalid dimensions",
    )
    for key in ("glyphs", "labels"):
        need(
            type(d[key]) is list and len(d[key]) == 2 and all(type(v) is str for v in d[key]),
            "Bad labels",
        )
    a, b = d["labels"]
    changes = [[u, v] for u, v in zip(a, b, strict=False) if u != v]
    need(
        len(a) == len(b)
        and changes == [d["glyphs"]]
        and all(c in "0123456789" for c in d["glyphs"]),
        "Invalid glyph pair",
    )
    paper, dark = d["paper"], d["dark"]
    need(type(paper) is type(dark) is int and 0 <= dark < paper <= 255, "Invalid scale")
    need(ints(d["thresholds"], 2), "Bad template interval")
    lo, hi = d["thresholds"]
    need(1 <= lo <= hi <= 255, "Invalid thresholds")
    need(
        type(d["source_sha256"]) is str and re.fullmatch("[0-9a-f]{64}", d["source_sha256"]),
        "Bad source digest",
    )

    def ink(x):
        return round(255 * min(paper - dark, max(0, paper - x)) / (paper - dark))

    def cell(p):
        need(ints(p, 2) and x0 <= p[0] < x1 and y0 <= p[1] < y1, "Coordinate outside crop")
        return (p[1] - y0) * w + p[0] - x0

    def border(i):
        y, x = divmod(i, w)
        return x in (0, w - 1) or y in (0, h - 1)

    need(type(d["seeds"]) is list and 0 < len(d["seeds"]) <= n, "Invalid seeds")
    starts = set(map(cell, d["seeds"]))
    need(
        len(starts) == len(d["seeds"]) and not any(map(border, starts)), "Repeated or boundary seed"
    )
    k = d["k"]
    need(
        type(k) is int and 0 < k <= n and type(d["paths"]) is list and len(d["paths"]) == k,
        "Bad path count",
    )
    sites = []
    used = set()
    for path in d["paths"]:
        need(type(path) is list and 2 <= len(path) <= n, "Bad route size")
        seq = list(map(cell, path))
        need(seq[0] in starts and border(seq[-1]), "Wrong route endpoints")
        for i, j in zip(seq, seq[1:], strict=False):
            y, x = divmod(i, w)
            v, u = divmod(j, w)
            need(
                abs(x - u) + abs(y - v) == 1 and j not in starts and j not in used,
                "Broken or shared route",
            )
            used.add(j)
            sites.append(j)
    values = decode(d["samples"], len(sites))
    need(all(ink(x) < lo for x in values), "A disclosed route traverses ink")
    need(type(d["prices"]) is list and len(d["prices"]) <= n, "Invalid price list")
    prices = {}
    for row in d["prices"]:
        need(ints(row, 3) and 0 < row[2] <= n, "Invalid price")
        i = cell(row[:2])
        need(i not in starts and i not in prices, "Invalid price support")
        prices[i] = row[-1]
    summary = dict(edit_lower_bound=k, disclosed_samples=len(sites), minimum_checked=False)
    if opening is not None:
        need(
            type(opening) is dict and opening.get("schema") == "inkproof.opening/1", "Wrong opening"
        )
        need(
            all(json.dumps(opening.get(key)) == json.dumps(d[key]) for key in LINKS),
            "Opening mismatch",
        )
        full = decode(opening.get("source"), n)
        need(crop is None or crop == full, "External crop mismatch")
        crop = full
    if crop is not None:
        need(
            len(crop) == n and sha256(crop).hexdigest() == d["source_sha256"],
            "Crop digest mismatch",
        )
        need(bytes(crop[i] for i in sites) == values, "Disclosed values differ from the crop")
        need(all(ink(crop[i]) < lo for i in starts), "A seed is dark in the source")
        # This graph includes every route usable at any threshold in the band.
        cost = {
            i: 1 + prices.get(i, 0) for i, x in enumerate(crop) if i not in starts and ink(x) < hi
        }
        need(set(prices) <= cost.keys(), "Prices outside the available graph")
        length = distance(cost, starts, w, h)
        total = sum(prices.values())
        need(k * length - total == len(sites), "Prices fail to prove minimum sample count")
        summary.update(minimum_checked=True, shortest_price=length, total_surcharge=total)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("disclosure", type=Path)
    p.add_argument("--opening", type=Path, help="previously verified full opening certificate")
    p.add_argument("--crop", type=Path, help="full raw 8-bit crop for the minimality check")
    a = p.parse_args()
    try:
        for path in (a.disclosure, a.opening, a.crop):
            if path:
                need(path.stat().st_size <= 8_000_000, "Input too large")
        result = verify(
            json.loads(a.disclosure.read_text()),
            opening=json.loads(a.opening.read_text()) if a.opening else None,
            crop=a.crop.read_bytes() if a.crop else None,
        )
    except (OSError, ValueError, RecursionError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
