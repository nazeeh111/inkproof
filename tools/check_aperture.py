"""Check one aperture disclosure in plain Python, with optional raw grayscale source."""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _numbers(seq, n):
    return type(seq) is list and len(seq) == n and all(type(x) is int for x in seq)


def _vector(obj, keys):
    return (
        type(obj) is dict
        and obj.keys() == keys
        and all(type(v) is int and v >= 0 for v in obj.values())
    )


def _strip(rows):
    """Counts for both halves, and row bitsets for each paper column."""
    n = len(rows[0]) // 2
    totals, pairs = [], []
    cols = [0] * (2 * n)
    paper = [0] * (2 * n)
    for y, row in enumerate(rows):
        left, r = row[:n].count(1), row[n:].count(1)
        totals.append(left + r)
        pairs.append(min(left, r))
        for x, v in enumerate(row):
            cols[x] += int(v == 1)
            if v == 0:
                paper[x] |= 1 << y
    return totals, pairs, cols, paper


def _intersect(columns):
    out = columns[0]
    for x in columns[1:]:
        out &= x
    return out


def _costs(rows, p):
    h, r = len(rows), p["radius"]
    w, g = p["stripe_width"], p["gap_width"]
    totals, pairs, cols, paper = _strip(rows)
    least = min(_intersect(paper[i : i + w]).bit_count() for i in range(2 * r - w + 1))
    return {
        "gap": min(sum(cols[i : i + g]) for i in range(r - g, r + 1)),
        "rule": max(0, p["stripe_rows"] + least - h),
        "sparse": sum(sorted(totals)[: h - p["body_rows"] + 1]),
        "unaligned": sum(sorted(pairs)[: h - p["shared_rows"] + 1]),
    }


def _paper_dual(paper, s, p):
    """Maximize a lower bound over all increasing lists of stripe starts."""
    dp = []
    for j in range(len(paper) - s + 1):
        bound = p
        common = _intersect(paper[j : j + s])
        for i in range(j - 1, -1, -1):
            common &= paper[i]
            bound = max(bound, dp[i] + p - common.bit_count())
        dp.append(bound)
    return p * len(dp) + (s - 1) * max(dp)


def _lower(rows, p, d):
    total, pairs, _, paper = _strip(rows)

    def feasible(xs, k):
        return [
            (a, d + (k - 1) * a)
            for a in range(1, d + 1)
            if sum(min(x, a) for x in xs) >= d + (k - 1) * a
        ]

    available = sum(x > 0 for x in pairs)
    body = feasible(total, p["body_rows"])
    overlap = feasible(pairs, p["shared_rows"])
    require(body and overlap, "No feasible cap")
    shared = min(target for _, target in overlap)
    r, g = p["radius"], p["gap_width"]
    repeated = max(
        0,
        d - sum(1 in row[r - g : r] for row in rows),
        d - sum(1 in row[r : r + g] for row in rows),
    )
    ink = min(
        max(
            target,
            2 * shared,
            target + 2 * shared - a * available,
            -(-target // a) + shared + repeated,
        )
        for a, target in body
    )
    return {
        "paper": _paper_dual(paper, p["stripe_width"], len(rows) - p["stripe_rows"] + d),
        "ink": ink,
    }


def check(record, source=None):
    """Verify sufficiency and, if given raw bytes, the claimed bounds."""
    keys = {
        "schema",
        "size",
        "sha256",
        "inner",
        "levels",
        "side",
        "allowance",
        "samples",
        "costs",
        "lower",
        "minimum_proved",
    }
    require(type(record) is dict and record.keys() == keys, "Unexpected fields")
    require(record["schema"] == "inkproof.aperture-proof/1", "Unknown version")
    require(_numbers(record["size"], 2), "Need integer dimensions")
    w, h = record["size"]
    require(1 <= w <= 4096 and 8 <= h <= 512, "Bad dimensions")
    r = h // 2
    require(_numbers(record["inner"], 4), "Invalid field box")
    left, u, t, v = record["inner"]
    require(u == 0 and v == h and 0 <= left < t <= w and t - left >= r, "Bad field")
    require(
        type(record["sha256"]) is str and re.fullmatch("[0-9a-f]{64}", record["sha256"]),
        "Invalid digest",
    )
    require(record["side"] in ("left", "right"), "Invalid side")
    cut = left if record["side"] == "left" else t
    require(r <= cut <= w - r, "Incomplete context")
    require(_numbers(record["levels"], 2), "Need integer cutoffs")
    lo, hi = record["levels"]
    require(0 <= lo < hi <= 255, "Incorrect cutoff order")
    k = record["allowance"]
    require(type(k) is int and 0 <= k < h, "Invalid sample allowance")
    p = {
        "radius": r,
        "stripe_width": -(-h // 20),
        "gap_width": -(-h // 6),
        "stripe_rows": -(-9 * h // 10),
        "body_rows": -(-h // 2),
        "shared_rows": -(-h // 4),
    }
    if source is not None:
        require(type(source) is bytes and len(source) == w * h, "Wrong raw source size")
        require(sha256(source).hexdigest() == record["sha256"], "Source digest mismatch")
    samples = record["samples"]
    require(type(samples) is list and 0 < len(samples) <= 2 * r * h, "Incorrect sample count")
    rows = [bytearray([2]) * (2 * r) for _ in range(h)]
    for item in samples:
        require(_numbers(item, 3), "Use [x,y,gray] integer samples")
        x, y, value = item
        col = x - cut + r
        require(0 <= col < 2 * r and 0 <= y < h and 0 <= value <= 255, "Sample out of range")
        require(rows[y][col] == 2, "Repeated sample")
        require(value <= lo or value >= hi, "Uninformative sample")
        if source is not None:
            require(source[w * y + x] == value, "Sample does not match source")
        rows[y][col] = int(value <= lo)
    measured = _costs(rows, p)
    require(
        _vector(record["costs"], measured.keys()) and record["costs"] == measured,
        "Incorrect distances",
    )
    require(min(measured.values()) > k, "Disclosure does not force a warning")
    lower = record["lower"]
    require(_vector(lower, {"paper", "ink"}), "Invalid bounds")
    require(
        sum(row.count(0) for row in rows) == lower["paper"] and sum(lower.values()) <= len(samples),
        "Inconsistent bounds",
    )
    exact = sum(lower.values()) == len(samples)
    require(record["minimum_proved"] is exact, "Invalid minimum claim")
    if source is not None:
        src = [
            bytes(1 if b <= lo else 0 if b >= hi else 2 for b in source[x : x + 2 * r])
            for x in range(cut - r, w * h, w)
        ]
        require(_lower(src, p, k + 1) == lower, "Source bound differs")
    return {
        "sufficient": True,
        "source_checked": source is not None,
        "minimum_proved": exact if source is not None else None,
        "samples": len(samples),
        "distance": min(measured.values()),
    }


def _parse(pairs):
    require(len(pairs) == len(dict(pairs)), "Duplicate key")
    return dict(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--source", type=Path, help="Row-major uint8 context, without headers")
    args = parser.parse_args()
    try:
        require(args.record.stat().st_size <= 32 * 1024**2, "Oversized disclosure")
        if args.source:
            require(args.source.stat().st_size <= 4096 * 512, "Oversized source")
        record = json.loads(args.record.read_bytes(), object_pairs_hook=_parse)
        result = check(record, args.source.read_bytes() if args.source else None)
    except (OSError, ValueError, RecursionError) as err:
        parser.error(str(err))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
