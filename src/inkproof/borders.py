"""Check whether a tight extraction box has hidden a nearby sign or point."""

from __future__ import annotations

import numpy as np

from .segments import Strip, segment


def inspect_edges(gray: np.ndarray, word: dict, words: list[dict], inside: Strip):
    """Return an extended region only when a separate, line-compatible mark was found.

    A bordering element may belong to a neighbor. Never cross another supplied
    word, consume digits outside the claim, or silently edit the original box.
    """
    x, y, r, b = word["box"]
    ht = inside.height
    if ht < 9 or not inside.marks or len(inside.marks) > 64:
        return None
    pad = round(0.66 * ht)
    left = max(0, x - pad)
    right = min(gray.shape[1], r + pad)
    top = max(0, y - round(ht * 0.22))
    bottom = min(gray.shape[0], b + round(ht * 0.22))
    if (right - left) * (bottom - top) > 200_000:
        return None
    for other in words:
        if other is word:
            continue
        x0, y0, x1, y1 = other["box"]
        if min(b, y1) <= max(y, y0):
            continue
        if x0 < r and x1 > x:
            return None
        if x1 <= x:
            left = max(left, x1)
        if x0 >= r:
            right = min(right, x0)
    if left >= x and right <= r:
        return None
    outer = segment(gray[top:bottom, left:right])
    if len(outer.marks) <= len(inside.marks) or len(outer.marks) > len(inside.marks) + 2:
        return None
    extra = []
    for mark in outer.marks:
        x_left, t, u, d = mark.rect
        if u + left <= x or x_left + left >= r:
            if mark.kind not in (".", ",", "·", "+", "-"):
                return None
            if min(abs(x - left - u), abs(x_left + left - r)) > 0.44 * ht:
                return None
            if not (d + top > y and t + top < b):
                return None
            extra.append([x_left + left, t + top, u + left, d + top])
    if len(outer.marks) != len(inside.marks) + len(extra):
        return None
    old = [(m.kind, m.rect[0] + x, m.rect[2] + x) for m in inside.marks]
    new = [
        (m.kind, m.rect[0] + left, m.rect[2] + left)
        for m in outer.marks
        if m.rect[2] + left > x and m.rect[0] + left < r
    ]
    if any(
        a[0] != c[0] or abs(a[1] - c[1]) > 1 or abs(a[2] - c[2]) > 1
        for a, c in zip(old, new, strict=True)
    ):
        return None
    return (left, top, right, bottom), outer, extra
