"""Exact perturbation bounds for a midpoint-based script placement rule.

Both boxes are fixed in an upright image, with y increasing downwards.
The geometry is a heuristic. Its stability does not certify the reading.
"""

from __future__ import annotations

from base64 import b64encode
from hashlib import sha256

import numpy as np

VERSION = "inkproof.trimmed/1"
TRIMS = ("raw", "budget", "2pct")


def _crop(gray, box):
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(type(v) is int for v in box):
        raise ValueError("Specify four integer coordinates per box")
    x, y, r, b = box
    if not (0 <= x < r <= gray.shape[1] and 0 <= y < b <= gray.shape[0]):
        raise ValueError("A box exceeds the source")
    if (r - x) * (b - y) > 32768:
        raise ValueError("Use at most 32,768 samples per mark")
    return gray[y:b, x:r]


def _trim(rule, m, budget):
    if rule == "2pct":
        return m // 50
    return budget if rule == "budget" else 0


def _prefix(patch, levels):
    """Counts through each row at every distinct shared cutoff."""
    h, w = patch.shape
    changes = np.searchsorted(levels, patch)
    keys = changes * h + np.arange(h)[:, None]
    counts = np.bincount(keys.ravel(), minlength=(len(levels) + 1) * h)
    hist = counts.reshape(-1, h)[:-1]
    ink = hist.cumsum(axis=0, dtype=np.int32).cumsum(axis=1, dtype=np.int32)
    paper = w * np.arange(1, h + 1, dtype=np.int32) - ink
    return ink, paper


def _endpoints(prefix, offset, choices, high, rule, budget):
    """Simultaneous extreme order statistics per (removals, insertions) and level."""
    ink, paper = prefix
    remove, insert = choices.T[:, :, None, None]
    total = ink[:, -1:] - remove + insert
    t = _trim(rule, total, budget)
    if high:
        # Erase the first ink and add the last paper. This minimizes every prefix.
        mass = np.maximum(ink - remove, 0) + np.maximum(insert - (paper[:, -1:] - paper), 0)
    else:
        mass = np.minimum(ink, ink[:, -1:] - remove) + np.minimum(paper, insert)
    lower = (mass > t).argmax(axis=2) + offset
    upper = (mass >= total - t).argmax(axis=2) + offset
    feasible = (remove <= ink[:, -1:]) & (insert <= paper[:, -1:])
    return lower, upper, feasible[:, :, 0]


def _mark(patch, box, threshold, choice, high, rule, budget):
    """Materialize a literal attaining edit set, breaking row ties in raster order."""
    ink = patch <= threshold
    x, y = box[:2]

    def take(mask, k, last):
        points = []
        if k:
            ids = np.flatnonzero(mask)
            for index in ids[-k:] if last else ids[:k]:
                row, col = divmod(int(index), mask.shape[1])
                points.append([x + col, y + row])
        return points

    remove = take(ink, choice[0], not high)
    insert = take(~ink, choice[1], high)
    for col, row in remove + insert:
        ink[row - y, col - x] ^= True
    rows = np.nonzero(ink)[0]
    m = len(rows)
    t = _trim(rule, m, budget)
    interval = [y + int(rows[t]), y + int(rows[-1 - t])] if m > 2 * t else None
    return dict(remove=remove, insert=insert, ink=m, t=t, interval=interval)


def _allocations(budget):
    # Sort by total cost to prefer short witnesses on ties.
    choices = [(d, k - d) for k in range(budget + 1) for d in range(k + 1)]
    pairs = [
        (sum(a) + sum(b), i, j)
        for i, a in enumerate(choices)
        for j, b in enumerate(choices)
        if sum(a) + sum(b) <= budget
    ]
    return np.asarray(choices, dtype=np.int32), np.asarray(sorted(pairs)).T[1:]


def trimmed_position(
    gray, base, operand, *, trim="budget", levels=(80, 176), budget=2, detail=True
):
    """Certify the midpoint decision across a shared threshold and edit budget.

    Use uint8 grayscale and half-open [left, top, right, bottom] boxes. At an
    integer cutoff in inclusive `levels`, samples at or below it are ink. Up
    to `budget` labels can change across both boxes together. Each endpoint
    discards zero ("raw"), the full budget ("budget"), or floor(edited ink / 50)
    ("2pct") samples. Select one rule before inspecting the result.

    The minus and plus margins equal 50 times the center difference minus or
    plus 9 times the inclusive base height. Each extremum has an attaining
    threshold and edits in image coordinates. An abstention has position None.
    With detail=False the receipt omits the source crop bytes only.
    """
    if not isinstance(gray, np.ndarray) or gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Use an 8-bit grayscale plane")
    if (
        not isinstance(levels, (list, tuple))
        or len(levels) != 2
        or not all(type(v) is int for v in levels)
        or not 0 <= levels[0] <= levels[1] <= 254
    ):
        raise ValueError("Use an ordered pair of integer cutoffs from 0 to 254")
    if type(budget) is not int or not 0 <= budget <= 4:
        raise ValueError("Use a label-change budget from zero to four")
    if type(trim) is not str or trim not in TRIMS or type(detail) is not bool:
        raise ValueError("Use trim raw, budget, or 2pct and Boolean detail")
    a, b = _crop(gray, base), _crop(gray, operand)
    if base[2] > operand[0]:
        raise ValueError("Supply a base on the left of the operand")
    origin = min(base[1], operand[1])
    if max(base[3], operand[3]) - origin > 512:
        raise ValueError("Keep both marks within a 512-pixel axis span")

    lo, hi = levels
    present = np.bincount(a.ravel(), minlength=256) + np.bincount(b.ravel(), minlength=256)
    active = np.r_[lo, lo + 1 + np.flatnonzero(present[lo + 1 : hi + 1])]
    data = [p.tobytes() for p in (a, b)]
    result = dict(
        schema=VERSION,
        boxes=[list(base), list(operand)],
        axis="y",
        levels=list(levels),
        budget=budget,
        trim=trim,
        distinct_thresholds=len(active),
        hashes=[sha256(crop).hexdigest() for crop in data],
    )
    if detail:
        result["crops"] = [b64encode(crop).decode("ascii") for crop in data]

    def witness(q, first, second, high):
        return dict(
            threshold=q,
            first=_mark(a, base, q, first, high, trim, budget),
            second=_mark(b, operand, q, second, not high, trim, budget),
        )

    # Minimum attainable ink occurs at lo after spending all possible erasures
    # on one mark. For 2pct every positive count leaves at least one sample.
    for i, patch in enumerate((a, b)):
        n = int(np.count_nonzero(patch <= lo))
        d = min(budget, n)
        if n - d <= 2 * _trim(trim, n - d, budget):
            edits = [(0, 0), (0, 0)]
            edits[i] = (d, 0)
            return dict(
                result,
                status="abstain",
                reason="insufficient_ink",
                position=None,
                undefined=witness(lo, *edits, False),
            )

    choices, (i, j) = _allocations(budget)
    pa, pb = _prefix(a, active), _prefix(b, active)
    margins = {"minus": {}, "plus": {}}
    for high, end in ((False, "lower"), (True, "upper")):
        al, au, ok_a = _endpoints(pa, base[1] - origin, choices, high, trim, budget)
        bl, bu, ok_b = _endpoints(pb, operand[1] - origin, choices, not high, trim, budget)
        valid = ok_a[i] & ok_b[j]
        delta = 25 * ((al + au)[i] - (bl + bu)[j])
        radius = 9 * (au - al + 1)[i]
        for name, scores in (("minus", delta - radius), ("plus", delta + radius)):
            scores[~valid] = np.iinfo(scores.dtype).min if high else np.iinfo(scores.dtype).max
            best = scores.argmax() if high else scores.argmin()
            pair, level = np.unravel_index(best, scores.shape)
            event = witness(int(active[level]), choices[i[pair]], choices[j[pair]], high)
            margins[name][end] = dict(event, value=int(scores[pair, level]))
    minus, plus = margins["minus"], margins["plus"]
    if minus["lower"]["value"] >= 0:
        position = "super"
    elif plus["upper"]["value"] <= 0:
        position = "sub"
    elif minus["upper"]["value"] < 0 < plus["lower"]["value"]:
        position = "baseline"
    else:
        return dict(
            result, status="abstain", reason="position_varies", position=None, margins=margins
        )
    return dict(result, status="bounded", position=position, margins=margins)
