"""A shared unknown threshold versus independently ambiguous samples.

Compute the minimum number of disagreements per slot over *all* global
integer thresholds in a range, with a bounded local offset at every pixel.
A branch covers a whole interval when even its relaxed completion cannot
improve any incumbent. Every finite optimum has a mask and a threshold.
"""

from __future__ import annotations

from base64 import b64encode

import numpy as np

from .positions import IMPOSSIBLE, _fill, _solutions, position_set

VERSION = "inkproof.exposure/1"


def tonal_band(crop: np.ndarray):
    """Working band for pale old-style type. No crop padding or text inputs."""
    if (
        not isinstance(crop, np.ndarray)
        or crop.dtype != np.uint8
        or crop.ndim != 2
        or not crop.size
    ):
        raise ValueError("Use a nonempty 8-bit grayscale rectangle")
    h = np.bincount(crop.ravel(), minlength=256).cumsum()
    lo = int(h.searchsorted((crop.size + 49) // 50))
    hi = int(h.searchsorted((9 * crop.size + 9) // 10))
    spread = hi - lo
    if spread < 36:
        return None
    return [lo + 40 * spread // 100, lo + 66 * spread // 100]


def choose(result, slots=None, *, budget=None):
    """Project an existing result onto an explicit, closed set of allowed slots.

    -1 is no point. An empty set and a set of multiple feasible positions
    both abstain. The optional ranking uses strictly less information than
    a compatibility claim and is never used to break either abstention.
    """
    n = result["digits"]
    if budget is None:
        budget = result["budget"]
    if type(budget) is not int or not 0 <= budget <= 32768:
        raise ValueError("Use an integer budget between 0 and 32,768")
    if slots is None:
        slots = list(range(-1, n))
    if (
        not isinstance(slots, (list, tuple))
        or len(slots) < 2
        or not all(type(v) is int and -1 <= v < n for v in slots)
        or len(set(slots)) != len(slots)
    ):
        raise ValueError("Use at least two distinct permitted positions")
    scores = sorted(
        (t["distance"], t["position"])
        for t in result["trials"]
        if t["position"] in slots and t["distance"] is not None
    )
    valid = sorted(pos for d, pos in scores if d <= budget)
    nominal = gap = None
    if len(scores) >= 2:
        gap = scores[1][0] - scores[0][0]
        if gap > 0:
            nominal = scores[0][1]
    return dict(
        budget=budget,
        slots=sorted(slots),
        compatible=valid,
        position=valid[0] if len(valid) == 1 else None,
        reason=(
            result["reason"]
            if not result["trials"]
            else "only_compatible_position"
            if len(valid) == 1
            else "ambiguous"
            if valid
            else "outside_model"
        ),
        nearest=nominal,
        margin=gap,
    )


def _optimize(crop, zones, digits, low, high, g):
    # A change in the possible/certain mask occurs at one of these starts.
    small = np.unique(crop).astype(np.int16)
    edges = (
        [low]
        + sorted({int(v) for v in np.r_[small - g, small + g] if low < v <= high})
        + [high + 1]
    )
    best = [IMPOSSIBLE] * (digits + 1)
    winners = [None] * (digits + 1)
    cover = []
    solves = 0

    def visit(left, r):
        nonlocal solves
        start, stop = edges[left], edges[r] - 1
        # Any admissible pixel choice in this branch is admitted here.
        dark, possible = crop <= start - g, crop <= stop + g
        solutions = list(_solutions(dark, possible, zones, digits))
        solves += 1
        costs = [v if v is not None else IMPOSSIBLE for _, v, _ in solutions]
        if r == left + 1:
            for i, (_, d, spans) in enumerate(solutions):
                if d is not None and d < best[i]:
                    best[i] = d
                    winners[i] = (start, spans)
        if all(v >= b for v, b in zip(costs, best, strict=True)):
            cover.append([start, stop, [v if v < IMPOSSIBLE else None for v in costs]])
            return
        mid = (left + r) // 2
        visit(left, mid)
        visit(mid, r)

    visit(0, len(edges) - 1)
    return best, winners, cover, solves, len(edges) - 1


def exposure_set(
    crop: np.ndarray, digits: int, *, style="baseline", budget=1, levels=None, drift=0, detail=True
):
    """All printed positions compatible with some single exposure.

    Each pixel can have an integer cutoff within ±drift of a shared
    cutoff. Ink is at or below the pixel's cutoff. For levels [a,b],
    the shared cutoff ranges inclusively from a+drift to b-1-drift.
    Registration, style, levels and digit count are fixed for all slots.
    """
    if type(drift) is not int or not 0 <= drift <= 127:
        raise ValueError("Use a nonnegative drift of at most 127 gray levels")
    base = position_set(crop, digits, style=style, budget=budget, levels=levels, detail=detail)
    base.update(schema=VERSION, drift=drift)
    if not base["levels"]:
        return base
    a, b = base["levels"]
    low, high = a + drift, b - 1 - drift
    if high < low:
        raise ValueError("The drift does not leave a shared threshold")
    base["thresholds"] = [low, high]
    if not base["trials"]:
        return base
    w, h = base["size"]
    if (high - low + 1) * w**2 * (h + digits) > 300_000_000:
        raise ValueError("Use a narrower exposure range or a smaller crop")
    zones = base["zones"]
    best, winners, cover, solves, classes = _optimize(crop, zones, digits, low, high, drift)
    if detail:
        base["cover"] = cover
    base.update(interval_solves=solves, level_classes=classes)
    for i, t in enumerate(base["trials"]):
        prior = t["distance"]
        if (prior is None and winners[i]) or (prior is not None and prior > best[i]):
            raise ArithmeticError("A constrained fit beats the free relaxation")
        t.clear()
        t.update(position=i - 1, free_distance=prior, threshold=None, spans=[], distance=None)
        if winners[i] is None:
            continue
        q, spans = winners[i]
        t.update(threshold=q, spans=spans, distance=best[i])
        if detail:
            dark, possible = crop <= q - drift, crop <= q + drift
            mask = _fill(possible, zones, spans, i - 1)
            if int(((dark & ~mask) | (~possible & mask)).sum()) != best[i]:
                raise ArithmeticError("Exposure witness disagrees with its optimum")
            t["mask"] = b64encode(np.packbits(mask).tobytes()).decode("ascii")
    pick = choose(base)
    if pick["position"] != base["position"]:
        base.pop("separation", None)
    base.update(
        status="unique" if pick["position"] is not None else "abstain",
        position=pick["position"],
        compatible=pick["compatible"],
        reason=pick["reason"],
    )
    return base
