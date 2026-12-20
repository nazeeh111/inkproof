"""Verify a sparse ordered-stroke disclosure with the Python standard library.

Without a raw crop this proves only that the disclosed pixels force the
specified subsequence, under stated assumptions and conditional on those
values. It cannot establish provenance, full-image fit or optimality.
Supply a row-major grayscale byte file to bind values to a complete source.
"""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path


def require(ok, what):
    if not ok:
        raise ValueError(what)


def integer(x, bound):
    return type(x) is int and 0 <= x < bound


def pair(a, bound):
    require(type(a) is list and len(a) == 2 and all(integer(v, bound) for v in a), "invalid pair")
    return a


def symbols(n, j):
    result = []
    for i in range(n + 1):
        if i:
            result.append("P")
        result.append("T" if i != j and i != n else "A")
    return result


def avoid(pattern, columns):
    """Cheapest column-by-column walk that never matches a whole pattern.

    A state is the greedy subsequence matcher. An unobserved site may
    always be paper. The per-column cost of *not* advancing is the number
    of relevant dark observations, or one if the whole column was paper.
    To advance A or T through a blank costs one at most, and advancing
    P through ink requires erasing the ink. We need not try that move
    when skipping is free, since advancing can never help avoidance.
    """
    price = [0] + [10**9] * (len(pattern) - 1)
    for ink, tall, paper in columns:
        result = price.copy()
        for stage, r in enumerate(pattern):
            defeat = {"A": ink, "T": tall, "P": paper}[r]
            result[stage] = price[stage] + defeat
            if stage and {"A": ink, "T": tall, "P": paper}[pattern[stage - 1]]:
                result[stage] = min(result[stage], price[stage - 1])
        price = result
    return min(price)


def smallest(pattern, full, h, d):
    """Separate forward optimization with unsplit, whole-column options.

    State tracks minimum mismatches needed to prevent each prefix.
    At most d relevant dark sites have a useful effect in a column.
    """
    states = {(0,) * len(pattern): 0}
    target = (d,) * len(pattern)
    work = 0
    for ink, tall, paper in full:
        if not ink and not paper:
            continue
        options = (
            [(h, {"P": 1, "A": 0, "T": 0})]
            if paper
            else [(k, {"P": 0, "A": k, "T": min(k, tall)}) for k in range(1, min(d, ink) + 1)]
        )
        work += len(options) * len(states)
        require(work <= 4000000, "minimum search exceeds checker budget")
        following = states.copy()
        for state, cost in states.items():
            for price, loss in options:
                after = tuple(
                    min(d if i == 0 else state[i - 1], state[i] + loss[s])
                    for i, s in enumerate(pattern)
                )
                following[after] = min(following.get(after, 10**9), cost + price)
        states = following
    return states.get(target)


def check(proof, crop=None, *, minimum=False):
    require(type(proof) is dict and proof.get("schema") == "inkproof.disclosure/1", "schema")
    keys = {
        "schema",
        "sha256",
        "size",
        "zone",
        "levels",
        "digits",
        "slot",
        "budget",
        "pattern",
        "status",
        "observations",
        "paper",
        "ink",
    }
    require(set(proof) == keys and proof["status"] == "forced", "need a detailed, forced proof")
    w, h = pair(proof["size"], 32769)
    require(
        0 < w * h <= 32768
        and type(proof["sha256"]) is str
        and re.fullmatch("[0-9a-f]{64}", proof["sha256"]),
        "source description",
    )
    low, high = pair(proof["levels"], 256)
    t, b = pair(proof["zone"], h + 1)
    require(low < high and t < b, "invalid band")
    n = proof["digits"]
    j = proof["slot"]
    k = proof["budget"]
    require(integer(n, 21) and integer(j, n) and integer(k, 32769), "invalid task")
    pattern = symbols(n, j)
    require(proof["pattern"] == "".join(pattern), "wrong pattern")
    require(not minimum or crop is not None, "optimality requires a complete source")
    if crop is not None:
        require(
            type(crop) is bytes
            and len(crop) == w * h
            and sha256(crop).hexdigest() == proof["sha256"],
            "source digest",
        )
    require(all(type(proof[m]) is list for m in ("ink", "paper")), "invalid observation lists")
    count = h * len(proof["paper"]) + len(proof["ink"])
    require(
        integer(proof["observations"], w * h + 1) and count == proof["observations"],
        "size mismatch",
    )
    columns = [[0, 0, 0] for _ in range(w)]
    seen = set()
    for row in proof["ink"]:
        require(type(row) is list and len(row) == 3, "invalid ink site")
        x, y, v = row
        require(
            integer(x, w) and integer(y, h) and integer(v, low + 1) and (x, y) not in seen,
            "not a fresh ink site",
        )
        require(crop is None or crop[y * w + x] == v, "ink value")
        seen.add((x, y))
        columns[x][0] += 1
        if y < t or y >= b:
            columns[x][1] += 1
    for row in proof["paper"]:
        require(type(row) is list and len(row) == 2, "invalid paper column")
        x, samples = row
        require(
            integer(x, w)
            and columns[x] == [0, 0, 0]
            and type(samples) is list
            and len(samples) == h
            and all(integer(v, 256) and v >= high for v in samples),
            "not a fresh paper column",
        )
        require(crop is None or crop[x::w] == bytes(samples), "paper value")
        columns[x][2] = 1
    distance = avoid(pattern, columns)
    require(distance > k, "disclosed values do not force the claimed subsequence")
    if minimum:
        full = []
        for x in range(w):
            col = crop[x::w]
            full.append(
                (
                    sum(v <= low for v in col),
                    sum(v <= low for v in col[:t] + col[b:]),
                    int(min(col) >= high),
                )
            )
        require(smallest(pattern, full, h, k + 1) == count, "not a minimum disclosure")
    return dict(
        pattern=proof["pattern"],
        distance=distance,
        observations=count,
        source_checked=crop is not None,
        minimum_checked=minimum,
    )


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--crop", type=Path, help="raw 8-bit row-major luminance bytes")
    parser.add_argument("--minimum", action="store_true")
    args = parser.parse_args()
    try:
        require(args.receipt.stat().st_size < 4000000, "receipt too large")
        data = json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
        crop = None
        if args.crop:
            require(args.crop.stat().st_size <= 32768, "crop too large")
            crop = args.crop.read_bytes()
        result = check(data, crop, minimum=args.minimum)
    except (KeyError, TypeError, ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
