"""Check an InkProof source-sample certificate using Python's standard library.

The bounds apply to a supplied pair, grid, fill range and shared convex mixture
of six views. Equality of observed bytes inside a tile is tested within the
crop. The physical process that produced those bytes remains an assumption.
"""

import argparse
import json
import re
from fractions import Fraction
from hashlib import sha256
from itertools import accumulate, combinations
from pathlib import Path
from runpy import run_path

# Explicit sibling path works under python -I -S, without importing InkProof.
_window = run_path(str(Path(__file__).with_name("check_window.py")))
_views, _decode = _window["_views"], _window["_decode"]
_require, _array, PAIRS = _window["_require"], _window["_array"], _window["PAIRS"]
FIELDS = set(
    "schema witness paper rounding preference repeat limits sample_count lower upper bounds "
    "reversal".split()
)
MAX_BYTES = 2 * 1024 * 1024


def _patch(capacities, w, h, gap):
    # Integral image. The maximum capacity is monotone in the square's side.
    rows = [[0] * (w + 1)]
    for start in range(0, w * h, w):
        partial = accumulate(capacities[start : start + w], initial=0)
        rows.append([v + s for v, s in zip(rows[-1], partial, strict=True)])

    def best(side):
        dx, dy = min(w, side), min(h, side)
        maximum = -1
        for y in range(h - dy + 1):
            top, bottom = rows[y], rows[y + dy]
            for x in range(w - dx + 1):
                value = bottom[x + dx] - bottom[x] - top[x + dx] + top[x]
                if value > maximum:
                    maximum = value
                    box = [x, y, x + dx, y + dy]
        return {"side": side, "capacity": maximum, "intersection": box}

    left, right = 1, max(w, h)
    while left < right:
        mid = (left + right) // 2
        if best(mid)["capacity"] >= gap:
            right = mid
        else:
            left = mid + 1
    return best(left)


def _metrics(src, a, b, w, h, sign):
    """Recompute the witness's *pixel* statistics before grouping into tiles."""
    losses = [[(v - t) ** 2 for v, t in zip(src, plane, strict=True)] for plane in (a, b)]
    left, right = losses
    gap = sum(left) - sum(right)
    _require(sign * gap > 0, "Incorrect or tied nominal preference")
    slopes = [2 * sign * (y - x) for x, y in zip(a, b, strict=True)]
    endpoints = [0 if m > 0 else 255 for m in slopes]
    caps = [(v - t) * m for v, t, m in zip(src, endpoints, slopes, strict=True)]
    peak = caps.index(max(caps))
    prefix = list(accumulate(sorted(caps, reverse=True)))
    return {
        "loss_a": sum(left),
        "loss_b": sum(right),
        "gap": gap,
        "separation": sum((x - y) ** 2 for x, y in zip(a, b, strict=True)),
        "favor_a": sum(x < y for x, y in zip(left, right, strict=True)),
        "favor_b": sum(x > y for x, y in zip(left, right, strict=True)),
        "flip_pixels": next(i for i, n in enumerate(prefix, 1) if n >= abs(gap)),
        "pin_pixels": next(i for i, n in enumerate(prefix, 1) if prefix[-1] - n < abs(gap)),
        "flip_patch": _patch(caps, w, h, abs(gap)),
        "strongest": {
            "xy": [peak % w, peak // w],
            "observed": src[peak],
            "replacement": endpoints[peak],
            "capacity": caps[peak],
        },
    }


def _same(a, b):
    # Python's usual equality treats true, 1 and 1.0 as equal.
    if type(a) is not type(b):
        return False
    if type(b) is dict:
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in b)
    if type(b) is list:
        return len(a) == len(b) and all(_same(a[i], v) for i, v in enumerate(b))
    return a == b


def _tiles(record):
    witness = record["witness"]
    fields = {"schema", "box", "labels", "source_sha256", "planes", "metrics"}
    _require(type(witness) is dict and witness.keys() == fields, "Unexpected witness fields")
    _require(witness["schema"] == "inkproof.witness/1", "Unknown witness schema")
    _require(_array(witness["labels"], 2, str), "Expected two witness labels")
    _require(_array(witness["box"], 4, int), "Invalid witness box")
    x0, y0, x1, y1 = witness["box"]
    w, h = x1 - x0, y1 - y0
    _require(0 <= x0 < x1 and 0 <= y0 < y1, "Invalid witness coordinates")
    _require(max(w, h) <= 512 and w * h <= 16384, "Frame too large")
    _require(_array(witness["planes"], 3, str), "Expected three witness planes")
    src, a, b = (_decode(t, w * h) for t in witness["planes"])
    _require(sha256(src).hexdigest() == witness["source_sha256"], "Source digest mismatch")
    metrics = _metrics(src, a, b, w, h, record["preference"])
    _require(_same(witness["metrics"], metrics), "Incorrect witness metrics")

    views = [_views(t, w, h, record["paper"], record["rounding"]) for t in (a, b)]
    sx, sy = record["repeat"]
    tiles = {}
    for pos, (v, va, vb) in enumerate(zip(src, *views, strict=True)):
        row, col = divmod(pos, w)
        key = (x0 + col) // sx, (y0 + row) // sy
        values = tiles.setdefault(key, [])
        _require(not values or values[0][0] == v, "Unequal source bytes within sample")
        values.append((v, va, vb))
    return tiles


def _bounds(tiles, sign, limits, budget):
    lo, hi = limits
    for i, j in PAIRS:
        observed = 0
        reductions = []
        for samples in tiles.values():
            slope = 0
            for v, a, b in samples:
                observed += sign * ((v - a[i]) * (v - a[j]) - (v - b[i]) * (v - b[j]))
                slope += sign * (b[i] + b[j] - a[i] - a[j])
            # Choose a single fill only after adding slopes over the whole
            # tile. Leaving a tile untouched is always allowed.
            old = samples[0][0]
            reductions.append(max(0, slope * (old - lo), slope * (old - hi)))
        yield observed - sum(sorted(reductions, reverse=True)[:budget])


def _solve(rows):
    """Solve an augmented square system exactly. Skip singular systems."""
    a = [list(map(Fraction, row)) for row in rows]
    for i in range(len(a)):
        pivot = next((j for j in range(i, len(a)) if a[j][i]), None)
        if pivot is None:
            return None
        a[i], a[pivot] = a[pivot], a[i]
        a[i] = [v / a[i][i] for v in a[i]]
        for j, row in enumerate(a):
            if i != j and row[i]:
                a[j] = [v - row[i] * u for v, u in zip(row, a[i], strict=True)]
    return [row[-1] for row in a]


def _positive(bounds):
    """Test strict copositivity by visiting every nonempty simplex face.

    Pick a global minimizer x with smallest support. On its face Qx=t1,
    sum(x)=1, hence t=x'Qx. A singular system would give a nonzero tangent d
    with Qd=c1. Multiplying by x' gives c=0. Moving along d then preserves the
    value up to a smaller face, contradicting the choice of support.
    """
    if min(bounds) > 0:
        return True
    q = [[0] * 6 for _ in range(6)]
    for (i, j), n in zip(PAIRS, bounds, strict=True):
        q[i][j] = q[j][i] = n
    for size in range(1, 7):
        for face in combinations(range(6), size):
            rows = [[q[i][j] for j in face] + [-1, 0] for i in face]
            solution = _solve(rows + [[1] * size + [0, 1]])
            if solution and min(solution[:-1]) > 0 and solution[-1] <= 0:
                return False
    return True


def _replay(reversal, tiles, upper, sign, limits):
    fields = {"weights", "changes", "before", "after", "denominator"}
    _require(type(reversal) is dict and reversal.keys() == fields, "Invalid reversal")
    weights, changes = reversal["weights"], reversal["changes"]
    _require(_array(weights, 6, str), "Expected six integer strings")
    _require(all(re.fullmatch("0|[1-9][0-9]{0,127}", w) for w in weights), "Invalid weight")
    weights = list(map(int, weights))
    scale = sum(weights)
    _require(scale > 0 and str(scale**2) == reversal["denominator"], "Invalid denominator")
    _require(type(changes) is list and len(changes) == upper, "Incorrect change count")
    fills = {}
    for change in changes:
        _require(_array(change, 3, int), "Invalid sample change")
        x, y, fill = change
        key = (x, y)
        _require(key in tiles and key not in fills, "Missing or repeated sample")
        _require(limits[0] <= fill <= limits[1], "Fill outside limits")
        _require(fill != tiles[key][0][0], "Sample unchanged")
        fills[key] = fill

    # Direct SSE evaluation, independent of the lower bound calculation.
    before = after = 0
    for key, samples in tiles.items():
        for v, a, b in samples:
            left = sum(w * t for w, t in zip(weights, a, strict=True))
            right = sum(w * t for w, t in zip(weights, b, strict=True))
            old, new = v * scale, fills.get(key, v) * scale
            before += sign * ((old - left) ** 2 - (old - right) ** 2)
            after += sign * ((new - left) ** 2 - (new - right) ** 2)
    _require(str(before) == reversal["before"] and str(after) == reversal["after"], "Wrong gap")
    _require(after <= 0 and (upper == 0 or before > 0), "No reversal")


def check(record, witness=None):
    """Return checked sample bounds, or raise ValueError on an invalid certificate."""
    _require(type(record) is dict and record.keys() == FIELDS, "Unexpected certificate fields")
    _require(record["schema"] == "inkproof.samples/1", "Unknown schema")
    _require(record["rounding"] in ("half_up", "half_even"), "Invalid rounding")
    _require(type(record["paper"]) is int and 0 <= record["paper"] <= 255, "Invalid paper")
    sign, repeat, limits = record["preference"], record["repeat"], record["limits"]
    _require(type(sign) is int and sign in (-1, 1), "Invalid preference")
    _require(_array(repeat, 2, int) and 1 <= min(repeat) <= max(repeat) <= 100000, "Bad repeat")
    _require(_array(limits, 2, int) and 0 <= limits[0] <= limits[1] <= 255, "Bad limits")
    tiles = _tiles(record)
    if witness is not None:
        _require(_same(witness, record["witness"]), "Witness mismatch")
    count, lower, upper = record["sample_count"], record["lower"], record["upper"]
    _require(type(count) is int and count == len(tiles), "Wrong sample count")
    _require(type(lower) is int and 0 <= lower <= count + 1, "Invalid lower bound")
    bounds = record["bounds"]
    if lower == 0:
        _require(bounds is None, "Unexpected bounds")
    else:
        _require(_array(bounds, len(PAIRS), int), "Expected 21 integer bounds")
        _require(bounds == list(_bounds(tiles, sign, limits, lower - 1)), "Incorrect bounds")
        _require(_positive(bounds), "Strict positivity not established")
    if upper is None:
        _require(record["reversal"] is None, "Unexpected reversal")
    else:
        _require(type(upper) is int and lower <= upper <= count, "Invalid upper bound")
        _replay(record["reversal"], tiles, upper, sign, limits)
    return {"sample_count": count, "lower": lower, "upper": upper, "preference": sign}


def _read(path):
    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs), "Duplicate JSON key")
        return obj

    def integer(s):
        _require(len(s) <= 20, "Oversize integer")
        return int(s)

    def reject(_):
        raise ValueError("Expected JSON integers only")

    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    _require(len(data) <= MAX_BYTES, "Oversize JSON file")
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique,
        parse_int=integer,
        parse_float=reject,
        parse_constant=reject,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--witness", type=Path, help="Require an exact external witness match")
    args = parser.parse_args()
    try:
        receipt = _read(args.certificate)
        bound_witness = _read(args.witness) if args.witness else None
        _require(not args.witness or bound_witness is not None, "Expected witness")
        print(json.dumps(check(receipt, bound_witness)))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
