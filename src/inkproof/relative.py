"""Sharp bounds for ordered ink pairs under threshold and pixel uncertainty.

A count compares two specified sets of printed samples on a known page
axis. It cannot name the glyphs or prove a semantic relationship. All
the input conditions and both attaining edit sets travel with the result.
"""

from __future__ import annotations

from base64 import b64encode
from hashlib import sha256
from math import gcd

import numpy as np

VERSION = "inkproof.relative/1"


def _check(gray, box):
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(type(x) is int for x in box):
        raise ValueError("Specify four integer coordinates per box")
    x, y, r, b = box
    if not (0 <= x < r <= gray.shape[1] and 0 <= y < b <= gray.shape[0]):
        raise ValueError("A box exceeds the source")
    if (b - y) * (r - x) > 32768:
        raise ValueError("Use at most 32,768 samples per mark")
    return gray[y:b, x:r]


def _rows(patch, start, span, levels):
    # Each column of the result counts ink at one axial coordinate
    # simultaneously for every distinct common exposure.
    n, h = len(levels), len(patch)
    changes = np.searchsorted(levels, patch.astype(np.int32))
    keys = changes * h + np.arange(h)[:, None]
    hist = np.bincount(keys.ravel(), minlength=(n + 1) * h).reshape(n + 1, h)
    ink = np.zeros((n, span), dtype=np.int64)
    room = np.zeros_like(ink)
    ink[:, start : start + h] = hist[:n].cumsum(axis=0)
    room[:, start : start + h] = patch.shape[1] - hist[:n].cumsum(axis=0)
    return ink, room


def _extreme(hist, k, high):
    """Histogram of the k lowest or highest individual samples."""
    order = hist[:, ::-1] if high else hist
    result = np.minimum(order, np.maximum(0, k - order.cumsum(1) + order))
    return result[:, ::-1] if high else result


def _variants(hist, empty, budget, high):
    add = [_extreme(empty, k, high) for k in range(budget + 1)]
    drop = [_extreme(hist, k, not high) for k in range(budget + 1)]
    cap = empty.sum(1)
    for cost in range(budget + 1):
        for i in range(cost + 1):
            j = cost - i
            mass = hist - drop[i] + add[j]
            yield cost, i, j, mass, mass.sum(1), cap >= j


def _max_order(a, b, budget):
    """Maximize A later than B under a single edit budget across both."""
    best = (-1, 1, None)
    early = [
        (cost, drop, add, 2 * mass.cumsum(1) - mass, total, ok)
        for cost, drop, add, mass, total, ok in _variants(*b, budget, False)
    ]
    for cost, w, x, a_hist, na, a_ok in _variants(*a, budget, True):
        for extra, y, z, count, nb, b_ok in early:
            if extra + cost > budget:
                break
            num = (a_hist * count).sum(1)
            den = 2 * na * nb
            # Exact comparisons. Bounds on area keep both products in int64.
            good = np.flatnonzero(a_ok & b_ok & (num * best[1] > den * best[0]))
            for i in good:
                n, d = int(num[i]), int(den[i])
                if n * best[1] > d * best[0]:
                    best = n, d, (int(i), (w, x), (y, z))
    return best


def _edits(a, box, counts, q, prefer_high, axis):
    width = a.shape[1]

    def first(ink, k, high):
        mask = a <= q if ink else a > q
        coords = np.flatnonzero(mask[::-1] if high else mask)
        edits = []
        for i in coords[:k]:
            y, x = divmod(int(i), width)
            if high:
                y = len(a) - 1 - y
            if axis == "x":
                y, x = x, y
            edits.append([x + box[0], y + box[1]])
        return edits

    return dict(
        remove=first(True, counts[0], not prefer_high), insert=first(False, counts[1], prefer_high)
    )


def _witness(best, a, b, boxes, levels, axis, *, invert=False):
    n, d, (i, one, two) = best
    if invert:
        n = d - n
        one, two = two, one
    g = gcd(n, d)
    q = int(levels[i])
    return dict(
        fraction=[n // g, d // g],
        threshold=q,
        first=_edits(a, boxes[0], one, q, not invert, axis),
        second=_edits(b, boxes[1], two, q, invert, axis),
    )


def ordered_ink(gray, first, second, *, axis="y", levels=(80, 176), budget=2, detail=True):
    """Fraction of cross-crop ink pairs where the second comes earlier.

    Equal coordinates contribute half. The first and second rectangles
    must be disjoint, in a common frame. Both use the same integer
    threshold, inclusive at each endpoint of levels. Cost counts stored
    ink/paper label changes over the two boxes together.
    """
    if not isinstance(gray, np.ndarray) or gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Use an 8-bit grayscale plane")
    if (
        not isinstance(levels, (tuple, list))
        or len(levels) != 2
        or not all(type(v) is int for v in levels)
        or not 0 <= levels[0] <= levels[1] <= 254
    ):
        raise ValueError("Use an ordered pair of integer cutoffs from 0 to 254")
    if type(budget) is not int or not 0 <= budget <= 4:
        raise ValueError("Use a label-change budget from zero to four")
    if axis not in ("x", "y") or type(detail) is not bool:
        raise ValueError("Use axis x or y and Boolean detail")
    p, q = _check(gray, first), _check(gray, second)
    if max(first[0], second[0]) < min(first[2], second[2]) and max(first[1], second[1]) < min(
        first[3], second[3]
    ):
        raise ValueError("Inspect disjoint mark boxes")
    boxes = [list(first), list(second)]
    idx = int(axis == "y")
    origin = min(first[idx], second[idx])
    span = max(first[idx + 2], second[idx + 2]) - origin
    if span > 512:
        raise ValueError("Keep both marks within a 512-pixel axis span")
    base = dict(
        schema=VERSION,
        boxes=boxes,
        axis=axis,
        levels=list(levels),
        budget=budget,
        hashes=[sha256(z.tobytes()).hexdigest() for z in (p, q)],
    )
    if detail:
        base["crops"] = [b64encode(z.tobytes()).decode("ascii") for z in (p, q)]
    if min(int((m <= levels[0]).sum()) for m in (p, q)) <= budget:
        return dict(base, status="abstain", reason="ink_may_disappear")
    present = np.unique(np.concatenate((p.ravel(), q.ravel())))
    active = np.r_[levels[0], present[(present > levels[0]) & (present <= levels[1])]].astype(
        np.int32
    )
    if axis == "x":
        p, q = p.T, q.T
    a = _rows(p, first[idx] - origin, span, active)
    b = _rows(q, second[idx] - origin, span, active)
    high = _witness(_max_order(a, b, budget), p, q, boxes, active, axis)
    low = _witness(_max_order(b, a, budget), p, q, boxes, active, axis, invert=True)
    return dict(base, status="bounded", distinct_thresholds=len(active), lower=low, upper=high)


def script_position(gray, base, operand, *, levels=(80, 176), budget=2, detail=True):
    """Selective vertical-placement heuristic on adjacent, separated symbols.

    The interval is exact under the stated perturbations. Its interpretation
    as a script position is heuristic and never proves exponent semantics.
    """
    r = ordered_ink(gray, base, operand, levels=levels, budget=budget, detail=detail)
    if base[2] > operand[0]:
        raise ValueError("Supply a base on the left of the operand")
    if r["status"] != "bounded":
        return dict(r, position=None)
    a, b = r["lower"]["fraction"]
    c, d = r["upper"]["fraction"]
    observed = None
    if 3 * a >= 2 * b:
        observed = "super"
    elif 3 * c <= d:
        observed = "sub"
    elif 8 * a >= 3 * b and 8 * c <= 5 * d:
        observed = "baseline"
    return dict(r, position=observed)
