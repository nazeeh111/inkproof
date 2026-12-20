"""Check a short-first-run proof without importing InkProof or image libraries.

The positional claim alone is checked against the disclosed values. Supply
a raw row-major byte file to verify their origin, full distance and smallest
size claims. No recognition label follows from this check.
"""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(i, limit=32769):
    return type(i) is int and 0 <= i < limit


def pair(x):
    require(type(x) is list and len(x) == 2 and all(number(v) for v in x), "integer pair")
    return x


def analyze(plane, w, body, levels):
    """Independent enumeration of every nonempty first interval."""
    lo, hi = levels
    top, bottom = body
    ink = []
    missing = []
    walls = []
    for x in range(w):
        column = plane[x::w]
        ink.append(sum(v is not None and v <= lo for v in column))
        walls.append(all(v is not None and v >= hi for v in column))
        bits = 0
        for v in column[top:bottom]:
            bits = (bits << 1) | int(v is not None and v >= hi)
        missing.append(bits)
    scores = {None: sum(ink)}
    before = 0
    for lft in range(w):
        gaps = 0
        rows = -1
        for x in range(lft, w):
            gaps += int(walls[x])
            rows &= missing[x]
            scores[lft, x + 1] = before + max(gaps, rows.bit_count())
        before += ink[lft]
    return scores, ink, walls, missing


def bound(d, h, w, ink, walls, missing):
    # At least d visible dark sites. For any x strictly before the
    # leftmost observed ink, a single-column start at x requires d
    # paper sites there. Starts at that first observed column either
    # have d barriers to the right or need d rows all the way across.
    start = next(i for i, v in enumerate(ink) if v)
    candidates = []
    barriers = [x for x in range(start, w) if walls[x]]
    if len(barriers) >= d:
        stop = barriers[d - 1]
        candidates.append(d + h * d + d * (stop - d + 1))
    rows = -1
    for v in missing[start:]:
        rows &= v
    if rows.bit_count() >= d:
        candidates.append(d + w * d)
    require(candidates, "infeasible certificate")
    return min(candidates)


def check(item, raw=None):
    require(type(item) is dict and item.get("schema") == "inkproof.leading/1", "schema")
    head = {
        "schema",
        "size",
        "sha256",
        "levels",
        "body",
        "budget",
        "status",
        "interval",
        "distance",
        "edits",
    }
    evidence = {"observations", "samples", "lower_bound", "minimum_proved"}
    forced = item["status"] == "forced"
    require(item["status"] in ("forced", "insufficient"), "unknown status")
    require(set(item) == (head | evidence if forced else head), "need a detailed record")
    w, h = pair(item["size"])
    require(
        w <= 512
        and 0 < w * h <= 32768
        and type(item["sha256"]) is str
        and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
        "invalid dimensions or digest",
    )
    k = item["budget"]
    d = item["distance"]
    require(number(k) and number(d, w * h + 1) and forced == (d > k), "distance or status")
    levels = lo, hi = pair(item["levels"])
    body = top, bottom = pair(item["body"])
    require(lo < hi < 256 and top < bottom <= h, "invalid band")
    span = item["interval"]
    if span is not None:
        span = tuple(pair(span))
        require(span[0] < span[1] <= w, "interval")
    require(type(item["edits"]) is list and len(item["edits"]) == d, "edit count")
    changes = {}
    for row in item["edits"]:
        require(type(row) is list and len(row) == 3, "edit triple")
        x, y, v = row
        require(
            number(x, w) and number(y, h) and number(v, 2) and (x, y) not in changes, "invalid edit"
        )
        changes[x, y] = v
    if raw is None:
        require(forced, "insufficiency requires the crop")
    else:
        require(
            type(raw) is bytes and len(raw) == w * h and sha256(raw).hexdigest() == item["sha256"],
            "crop digest",
        )
        costs, ink, walls, missing = analyze(raw, w, body, levels)
        require(costs[span] == min(costs.values()) == d, "incorrect full minimum")
        edited = list(raw)
        for (x, y), v in changes.items():
            j = y * w + x
            require(raw[j] >= hi if v else raw[j] <= lo, "edit was unnecessary")
            edited[j] = 0 if v else 255
        require(analyze(edited, w, body, levels)[0][span] == 0, "rival not attained")
    if not forced:
        return dict(source_checked=True, forced=False, distance=d)

    plane = [None] * (w * h)
    n = item["observations"]
    lower = item["lower_bound"]
    require(
        number(n, w * h + 1)
        and number(lower, n + 1)
        and lower > 0
        and type(item["samples"]) is list
        and n == len(item["samples"]),
        "invalid sample count",
    )
    for sample in item["samples"]:
        require(type(sample) is list and len(sample) == 3, "sample triple")
        x, y, v = sample
        require(
            number(x, w) and number(y, h) and number(v, 256) and not lo < v < hi, "uncertain sample"
        )
        pos = y * w + x
        require(
            plane[pos] is None and (raw is None or raw[pos] == v), "changed or duplicate sample"
        )
        plane[pos] = v
    sparse = min(analyze(plane, w, body, levels)[0].values())
    require(k < sparse <= d, "sparse values do not justify exclusion")
    require(item["minimum_proved"] is (n == lower), "inconsistent optimality label")
    if raw is not None:
        require(lower == bound(k + 1, h, w, ink, walls, missing), "wrong lower bound")
    return dict(
        forced=True,
        observations=n,
        sparse_distance=sparse,
        source_checked=raw is not None,
        minimum_checked=raw is not None and n == lower,
    )


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate key")
    return dict(pairs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    p.add_argument("--crop", type=Path, help="original row-major luminance bytes")
    args = p.parse_args()
    try:
        require(args.receipt.stat().st_size < 4000000, "receipt too large")
        obj = json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
        if args.crop:
            require(args.crop.stat().st_size <= 32768, "crop too large")
        result = check(obj, args.crop.read_bytes() if args.crop else None)
    except (ValueError, KeyError, OSError, TypeError, RecursionError) as exc:
        p.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
