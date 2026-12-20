"""Which positions of one decimal mark are compatible with a crop?

A digit is a run of occupied columns crossing a central strip of rows.
A point has a separate run in a specified vertical zone. All glyphs may
vary independently, without a font bank or a recognized digit identity.
Only the number of digits is given. Scores are exact edit counts for
this restricted geometric model, not probabilities of correct readings.
"""

from __future__ import annotations

from base64 import b64encode
from hashlib import sha256

import numpy as np

from .source import load

IMPOSSIBLE = 1_000_000
VERSION = "inkproof.positions/1"


def _contrast(gray):
    levels = np.bincount(gray.ravel(), minlength=256)
    total = gray.size
    if 100 * int(levels[0] + levels[-1]) >= 98 * total and levels[0] > 0 and levels[-1] > 0:
        return 191, 239
    cumulative = levels.cumsum()
    ink = int(cumulative.searchsorted((total + 49) // 50))
    paper = int(cumulative.searchsorted((total * 9 + 9) // 10))
    if paper - ink < 36:
        return None
    # Darker than the middle of the measured range is certainly ink.
    # The pale end of a 20 percentage point band is certainly paper.
    return ink + (paper - ink) // 2, paper - 3 * (paper - ink) // 10


def _zones(dark, style):
    """Freeze the registration before asking whether an explanation exists."""
    mass = dark.sum(1, dtype=np.int64)
    trim = int(mass.sum()) // 100
    t = int(mass.cumsum().searchsorted(trim, side="right"))
    b = len(mass) - int(mass[::-1].cumsum().searchsorted(trim, side="right"))
    h = b - t
    if h < 7:
        return None
    if style == "baseline":
        dot = [t + (2 * h) // 5, min(b + h // 5, len(mass))]
    else:
        dot = [max(0, t - h // 5), t + (2 * h + 2) // 3]
    return {
        "body": [t + h // 5, b - h // 5],
        "point": dot,
        "max_width": (2 * h + 2) // 3,
        "vertical_extent": [t, b],
    }


def _prefix(v):
    return np.concatenate(([0], np.cumsum(v, dtype=np.int64)))


def _diff(a):
    return a[None, :] - a[:, None]


def _edges(dark, possible, zones):
    """Costs for every half-open interval. Row i, column j denotes [i,j)."""
    w = dark.shape[1]
    width = _diff(np.arange(w + 1))
    t, b = zones["body"]
    # To cross all required rows and columns, add one pixel per
    # matched empty row / column, then cover the unmatched remainder.
    empty = _diff(_prefix(~possible.any(0)))
    missing = np.zeros_like(empty)
    for row in possible[t:b]:
        missing += _diff(_prefix(row)) == 0
    digit = np.where(width > 0, np.maximum(empty, missing), IMPOSSIBLE)
    costs = _prefix(dark.sum(0))
    lft, r = zones["point"]
    zone = possible[lft:r]
    # In addition to the horizontal span, require three ink samples.
    # There is no dot-specific shape prior within the vertical zone.
    absent = _diff(_prefix(~zone.any(0)))
    extra = 3 - _diff(_prefix(zone.sum(0)))
    outside = _diff(costs - _prefix(dark[lft:r].sum(0)))
    dot = np.where(
        (width > 0) & (width <= zones["max_width"]) & (width * len(zone) >= 3),
        outside + np.maximum(extra, absent),
        IMPOSSIBLE,
    )
    return digit, dot, costs


def _sweep(digit, blanks, n):
    """End a digit at e, then include at least one blank separator.

    F[k,x] is a prefix of x columns holding k digits and trailing
    whitespace. F[0,x] can also be empty. Keep predecessor coordinates
    so every finite result has a simultaneous attaining completion.
    """
    size = len(blanks)
    values = [blanks]
    starts = [None]
    ends = [None]
    for _ in range(n):
        choices = values[-1][:, None] + digit
        begin = np.argmin(choices, axis=0)
        ending = choices[begin, np.arange(size)]
        fees = ending - blanks
        # Earliest index attaining each prefix minimum.
        running = np.minimum.accumulate(fees)
        improved = np.r_[True, running[1:] < running[:-1]]
        index = np.maximum.accumulate(np.where(improved, np.arange(size), 0))
        values.append(np.r_[IMPOSSIBLE, blanks[1:] + running[:-1]])
        starts.append(begin)
        ends.append(index)
    return values, starts, ends, ending


def _unwind(bank, k, bound, exact=False):
    digits = []
    while k:
        end = bound if exact else int(bank[2][k][bound - 1])
        start = int(bank[1][k][end])
        digits.append([start, end])
        bound, k, exact = start, k - 1, False
    return digits[::-1]


def _solutions(dark, possible, zones, n):
    """All positions share the same digit prefix and suffix computations."""
    digit, dot, blank = _edges(dark, possible, zones)
    w = dark.shape[1]
    forward = _sweep(digit, blank, n)
    back = _sweep(digit[::-1, ::-1].T, blank[-1] - blank[::-1], n)
    costs = forward[3] + blank[-1] - blank
    finish = int(costs.argmin())
    if costs[finish] < IMPOSSIBLE:
        yield -1, int(costs[finish]), _unwind(forward, n, finish, True)
    else:
        yield -1, None, []
    for j in range(n):
        costs = forward[0][j][:, None] + dot + back[0][n - j][None, ::-1]
        x, r = map(int, np.unravel_index(costs.argmin(), costs.shape))
        cost = int(costs[x, r])
        if cost >= IMPOSSIBLE:
            yield j, None, []
            continue
        suffix = _unwind(back, n - j, w - r)
        spans = _unwind(forward, j, x) + [[x, r]] + [[w - b, w - a] for a, b in reversed(suffix)]
        yield j, cost, spans


def _fill(possible, zones, spans, slot):
    """Construct a closest completion, including choices for unknown samples."""
    out = np.zeros_like(possible)
    for i, (x, r) in enumerate(spans):
        is_dot = i == slot
        y, b = zones["point"] if is_dot else (0, len(possible))
        mark = out[y:b, x:r]
        mark[:] = possible[y:b, x:r]
        a, c = zones["body"]
        rows = [] if is_dot else [int(t) + a for t in np.flatnonzero(~mark[a:c].any(1))]
        cols = np.flatnonzero(~mark.any(0))
        for j in range(max(len(rows), len(cols))):
            mark[rows[j] if j < len(rows) else 0, cols[j] if j < len(cols) else 0] = True
        if is_dot:
            needed = max(0, 3 - int(mark.sum()))
            for row, col in np.argwhere(~mark)[:needed]:
                mark[row, col] = True
    return out


def _strip_proof(dark, possible, zones, n, k, slot):
    """Try a sparse count obstruction independent of all fitted digit shapes.

    A band of k+1 full paper columns cannot be bridged with k edits.
    k+1 marked samples cannot all be deleted either. An anchor outside
    the point zone prevents its island from playing the point role.
    """
    if slot < 0:
        return None
    gap = ~possible.any(0)
    intervals = np.flatnonzero(np.diff(np.pad((~gap).astype(np.int8), 1))).reshape(-1, 2)
    islands = [(int(a), int(b)) for a, b in intervals if dark[:, a:b].any()]
    if len(islands) != n + 1:
        return None
    t, b = zones["point"]
    anchors = []
    bars = []
    for i, (lft, r) in enumerate(islands):
        sites = dark[:, lft:r].copy()
        if i not in (slot, n):
            sites[t:b] = False
        choices = np.argwhere(sites)
        if len(choices) <= k:
            return None
        anchors.append([[int(col) + lft, int(row)] for row, col in choices[: k + 1]])
        if i:
            start = islands[i - 1][1]
            white = [int(v) + start for v in np.flatnonzero(gap[start:lft])]
            if len(white) <= k:
                return None
            bars.append(white[: k + 1])
    return dict(anchors=anchors, barriers=bars, observations=(k + 1) * (n * len(dark) + n + 1))


def position_set(
    crop: np.ndarray, digits: int, *, style="baseline", budget=1, levels=None, detail=True
) -> dict:
    """Find every possible decimal position (including none) in a grayscale crop.

    Supply only the number of digits. Position -1 means unmarked, 0 means
    a leading mark and j means a mark after j digits. No trailing mark.
    The budget counts mislabeled certain pixels within the fixed frame.
    Pixels strictly between the two thresholds are entirely free.
    """
    if (
        not isinstance(crop, np.ndarray)
        or crop.dtype != np.uint8
        or crop.ndim != 2
        or not crop.size
    ):
        raise ValueError("Use a nonempty 8-bit grayscale rectangle")
    h, w = crop.shape
    if h > 160 or w > 512 or h * w > 32768:
        raise ValueError("Use a field up to 512 by 160 with at most 32,768 pixels")
    if (
        type(digits) is not int
        or not 1 <= digits <= 20
        or type(budget) is not int
        or not 0 <= budget <= 32768
    ):
        raise ValueError("Use 1–20 digits and a nonnegative integer budget at most 32,768")
    if style not in ("baseline", "raised") or type(detail) is not bool:
        raise ValueError("Use baseline or raised style and a Boolean detail option")
    if levels is None:
        levels = _contrast(crop)
    elif (
        not isinstance(levels, (tuple, list))
        or len(levels) != 2
        or any(type(v) is not int for v in levels)
        or not 0 <= levels[0] < levels[1] <= 255
    ):
        raise ValueError("Choose ordered byte thresholds for certain ink and paper")
    result = dict(
        schema=VERSION,
        size=[w, h],
        digits=digits,
        style=style,
        budget=budget,
        sha256=sha256(crop.tobytes()).hexdigest(),
        levels=list(levels) if levels else None,
        status="abstain",
        position=None,
        compatible=[],
        trials=[],
    )
    if detail:
        result["source"] = b64encode(crop.tobytes()).decode("ascii")
    if not levels:
        return dict(result, reason="low_contrast")
    dark = crop <= levels[0]
    possible = crop < levels[1]
    zones = _zones(dark, style)
    if not zones:
        return dict(result, reason="short")
    result.update(zones=zones, uncertain=int(np.count_nonzero(possible & ~dark)))
    for slot, cost, spans in _solutions(dark, possible, zones, digits):
        row = dict(position=slot, distance=cost, spans=spans)
        if cost is not None:
            if cost <= budget:
                result["compatible"].append(slot)
            if detail:
                fill = _fill(possible, zones, spans, slot)
                if int(((dark & ~fill) | (~possible & fill)).sum()) != cost:
                    raise ArithmeticError("The attaining mask does not match the optimum")
                row["mask"] = b64encode(np.packbits(fill).tobytes()).decode("ascii")
        result["trials"].append(row)
    valid = result["compatible"]
    if not valid:
        result["reason"] = "outside_model"
    elif len(valid) > 1:
        result["reason"] = "ambiguous"
    else:
        result.update(status="unique", position=valid[0], reason="only_compatible_position")
        if detail:
            strip = _strip_proof(dark, possible, zones, digits, budget, valid[0])
            if strip:
                result["separation"] = strip
    return result


def locate_point(source, box, digits: int, *, page=1, dpi=180, **options):
    """Bind a position set to top-left, half-open coordinates on an original page."""
    if not isinstance(box, (list, tuple)) or len(box) != 4 or not all(type(i) is int for i in box):
        raise ValueError("Specify four integer coordinates")
    images, digest, _ = load(source, dpi=dpi, pages=[page])
    im = images[0]
    x, y, r, b = box
    if not (0 <= x < r <= im.gray.shape[1] and 0 <= y < b <= im.gray.shape[0]):
        raise ValueError("Crop is outside this page")
    result = position_set(im.gray[y:b, x:r], digits, **options)
    result.update(
        origin=dict(box=list(box), page=page, dpi=dpi, file_sha256=digest, page_sha256=im.digest)
    )
    return result
