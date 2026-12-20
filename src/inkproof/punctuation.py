"""Locate a single internal separator or decide that none was printed.

The estimator uses digit count, adjacent strokes and local component geometry.
It never consumes digit identities, source labels, templates or OCR scores.
No assumption about the numerical meaning of a separator follows.
"""

from __future__ import annotations

from collections import Counter

import cv2
import numpy as np


def _runs(v):
    return np.flatnonzero(np.diff(np.pad(v.astype(np.int8), 1))).reshape(-1, 2)


def _lines(m, legacy=False):
    # A border rule must be outside the central half of the field.
    # Work on the binarization only. No repair of the source image.
    h, w = m.shape
    if min(h, w) < 8:
        return
    for view in (m, m.T):
        n = len(view)
        dense = view.mean(1) >= (0.80 if legacy else 0.92)
        if not legacy:
            # A serifed 1 can cover more than 80% of the rows. A cutting
            # rule must also reach both margins of this aperture.
            dense &= view[:, :2].any(1) & view[:, -2:].any(1)
        for i, j in _runs(dense):
            if j <= 0.23 * n or i >= 0.77 * n:
                view[i:j] = 0


def _trim(mask, legacy=False):
    a = mask.copy()
    _lines(a, legacy=legacy)
    n, parts, stats, _ = cv2.connectedComponentsWithStats(a.astype(np.uint8), 8)
    if n < 2 or n > 512:
        return None
    h, w = a.shape
    # Reject narrow boundary rules, but keep partial side characters visible.
    x, y, ww, hh, size = stats.T
    rule = ((ww > h * 0.6) & (hh * 5 < ww) & ((y <= 1) | (y + hh >= h - 1))) | (
        (hh > h * 0.75) & (ww * 6 < hh) & ((x <= 1) | (x + ww >= w - 1))
    )
    use = (size >= 2) & ~rule
    use[0] = False
    if not np.any(use):
        return None
    return use[parts]


def _projection(m, n):
    if m is None:
        return None
    rows = _runs(m.any(0))
    if len(rows) not in (n, n + 1):
        return None
    vertical = [int(m[:, x:r].any(1).sum()) for x, r in rows]
    if len(rows) == n:
        return -1
    j = vertical.index(min(vertical))
    return j if vertical.count(vertical[j]) == 1 and 0 < j < n else None


def _component(m, n):
    if m is None:
        return None
    k, _, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
    if k <= n or k > 512:
        return None
    ranked = sorted(
        ((int(h), int(s), int(x), int(y), int(w)) for x, y, w, h, s in stats[1:]), reverse=True
    )
    digits = ranked[:n]
    height = digits[n // 2][0]
    if height < 6 or digits[-1][0] < 0.55 * height or digits[0][0] > 1.45 * height:
        return None
    centers = sorted(x + w / 2 for _, _, x, _, w in digits)
    marks = []
    for h, s, x, _y, w in ranked[n:]:
        if s < max(2, height**2 * 0.005) or not centers[0] < x + w / 2 < centers[-1]:
            continue
        if h > 0.65 * height or w > 0.52 * height:
            return None
        marks.append(sum(c < x + w / 2 for c in centers))
    return -1 if not marks else marks[0] if len(marks) == 1 else None


def _ranks(m, n):
    """Minimize missing stroke coverage plus unexplained foreground.

    Each digit must cross the central band and occupy a plausible horizontal
    span. A mark is a short run. Any blank seam can serve as a separator.
    Candidate comparison includes the cost of all ignored exterior ink.
    """
    if m is None:
        return None
    h, w = m.shape
    total = int(m.sum())
    if total < 6 * n:
        return None
    # Work relative to a robust extent measured on foreground mass.
    mass = m.sum(1)
    trim = total // 28
    top = int(mass.cumsum().searchsorted(trim, side="right"))
    bottom = h - int(mass[::-1].cumsum().searchsorted(trim, side="right"))
    H = bottom - top
    if H < 7:
        return None
    t = top + H // 5
    b = bottom - H // 5
    # Prefix data give the minimum completion for every interval in parallel.
    X = np.arange(w + 1, dtype=np.int64)

    def diff(x):
        return x[None, :] - x[:, None]

    def prefix(x):
        return np.r_[0, x.cumsum(dtype=np.int64)]

    width = diff(X)
    c = m.sum(0)
    ink = prefix(c)
    size = diff(ink)
    lost = diff(prefix(c == 0))
    holes = np.zeros_like(width)
    for line in m[t:b]:
        holes += diff(prefix(line)) == 0
    gap = np.maximum(holes, lost)
    # Width and mass losses discourage swallowing two digits into one or
    # explaining an empty interval by a very thin stroke.
    small = np.maximum(0, (H * 22 + 99) // 100 - width)
    broad = np.maximum(0, width - (H * 77 + 99) // 100)
    deficit = np.maximum(0, (4 * H * H + 99) // 100 - size)
    digit = np.maximum(gap, deficit) + small + broad
    inf = 1000000
    digit = np.where((width > 0) & (size > 0) & (width <= H * 3 // 2), digit, inf)
    expected = max(3, (H * H + 99) // 100)
    # Admissible vertical slabs include commas and raised points, but
    # must not cover both the upper and lower parts of a whole digit.
    costs = []
    step = max(1, H // 7)
    for level in range(max(0, top - H // 8), min(h, bottom + H // 6), step):
        high = min(h, level + max(3, (H + 1) // 2))
        q = m[level:high]
        content = diff(prefix(q.sum(0)))
        empty = diff(prefix(~q.any(0)))
        fee = size - content + np.maximum(empty, expected - content)
        costs.append(np.where((high - level) * width >= expected, fee, inf))
    mark = np.minimum.reduce(costs)
    mark = np.where((width > 0) & (width <= max(3, H // 2)) & (size >= 2), mark, inf)

    def run(D, skip):
        # V[j,i] gives the minimum cost of j digit intervals and a final
        # separator in the first i columns. Scores are evaluated separately
        # from the no-gutter terminal state for a bare numeral.
        vals = [skip]
        for _ in range(n):
            last = (vals[-1][:, None] + D).min(axis=0)
            best = np.minimum.accumulate(last - skip)
            vals.append(np.r_[inf, skip[1:] + best[:-1]])
        return vals, int(np.min(last + skip[-1] - skip))

    f, unmarked = run(digit, ink)
    rev, _ = run(digit[::-1, ::-1].T, ink[-1] - ink[::-1])
    tested = [(unmarked, -1, [])]
    for j in range(1, n):
        a = f[j][:, None] + mark + rev[n - j][None, ::-1]
        lft, r = map(int, np.unravel_index(a.argmin(), a.shape))
        tested.append((int(a[lft, r]), j, [lft, r]))
    tested.sort()
    win = tested[0]
    if win[0] >= inf:
        return None
    return dict(
        order=tested,
        position=win[1] if win[0] < tested[1][0] else None,
        height=H,
        extent=[top, bottom],
        margin=tested[1][0] - win[0],
        cost=win[0],
    )


def votes(a, n, *, legacy=False):
    if not (
        isinstance(a, np.ndarray)
        and a.ndim == 2
        and a.dtype == np.uint8
        and a.size
        and a.size <= 32768
        and a.shape[1] <= 384
        and a.shape[0] <= 180
    ):
        raise ValueError(
            "Supply an 8-bit grayscale crop up to 384 × 180 with at most 32,768 pixels"
        )
    if type(n) is not int or not 2 <= n <= 12:
        raise ValueError("Supply 2–12 digits")
    q = int(cv2.threshold(a, 0, 255, cv2.THRESH_OTSU | cv2.THRESH_BINARY)[0])
    x = np.bincount(a.ravel(), minlength=256)
    lo, hi = np.flatnonzero(x)[[0, -1]]

    records = []
    if hi - lo < 36:
        return records
    delta = (int(hi) - int(lo)) // 12
    seen = set()
    for t in [q, max(int(lo), q - delta), min(int(hi) - 1, q + delta)]:
        raw = a <= t
        mass = int(raw.sum())
        if mass in seen:
            continue
        seen.add(mass)
        cut = _trim(raw, legacy=legacy)
        info = _ranks(cut, n)
        records.append(
            dict(
                threshold=t,
                projection=_projection(raw, n),
                clean=_projection(cut, n),
                connected=_component(cut, n),
                rank=info,
            )
        )
    return records


def decide(records):
    keys = ["projection", "clean", "connected", "rank"]
    result = {}
    decisions = []
    for k in keys:
        vals = [t[k] if k != "rank" else t[k]["position"] if t[k] else None for t in records]
        usable = [m for m in vals if m is not None]
        result[k] = vals[0] if vals else None
        result[k + "_vote"] = winner(usable)
        result[k + "_stable"] = result[k] if len(set(vals)) == 1 and vals else None
        if k != "projection":
            decisions += usable
    result["combined"] = winner(decisions)
    result["agreement"] = (
        result["combined"] if len(set(decisions)) == 1 and len(decisions) >= 2 else None
    )
    result["confirmed"] = (
        result["combined"]
        if result["rank_vote"] == result["connected_vote"] == result["combined"]
        else None
    )
    result["margin"] = (
        result["rank"]
        if records and records[0]["rank"] and records[0]["rank"]["margin"] >= 2
        else None
    )
    return result


def winner(v):
    pairs = Counter(v).most_common()
    if not pairs or len(pairs) > 1 and pairs[0][1] == pairs[1][1]:
        return None
    return pairs[0][0]
