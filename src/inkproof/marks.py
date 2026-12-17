"""A local challenge to empty paper, with a worst-case erasure witness.

Freeze the aperture, the seven independent shapes and the contrast range.
The sign test is exact under any convex mixture of the shifted stamps at
any allowed exposures. It cannot distinguish punctuation from identical dirt.
"""

from __future__ import annotations

from base64 import b64encode
from hashlib import sha256

import numpy as np

from .numeric import DIGITS
from .opening import _views
from .raster import FACES, stretch, typeset
from .segments import segment

PROBES = ("nominal", "right", "left", "down", "up", "blur")
SYMBOLS = (".", "·", ",", "-", "+")


def _encode(array):
    return b64encode(array.tobytes()).decode("ascii")


def _cut(gray, box):
    x, y, r, b = box
    return gray[y:b, x:r]


def _white(clip):
    return all(a.min() == 255 for a in (clip[0], clip[-1], clip[:, 0], clip[:, -1]))


def _frame(page, box):
    if not isinstance(page, np.ndarray) or page.ndim != 2 or page.dtype != np.uint8:
        raise ValueError("Expected an 8-bit grayscale page")
    if not isinstance(box, (tuple, list)) or len(box) != 4 or any(type(z) is not int for z in box):
        raise ValueError("Use four integer coordinates")
    x, y, r, b = box
    if not 1 <= x < r < page.shape[1] or not 1 <= y < b < page.shape[0]:
        raise ValueError("The box needs a one-pixel exterior margin")
    return [x - 1, y - 1, r + 1, b + 1]


def mark_certificate(page: np.ndarray, box, glyph=".") -> dict:
    """Contrast a proposed impression with blank paper on a fixed local frame.

    The box is the suggested mark's tight source rectangle. Its one-pixel
    neighborhood must be present and white. The returned erasure count can
    be zero, meaning that a permitted rendering already loses or ties.
    """
    frame = _frame(page, box)
    x, y, r, b = box
    w, h = r - x, b - y
    if not 2 <= min(w, h) <= max(w, h) <= 64 or glyph not in SYMBOLS:
        raise ValueError("Use a 2–64 pixel mark and one of . · , - +")
    observed = _cut(page, frame)
    if not _white(observed) or observed.min() == 255:
        raise ValueError("Expected isolated visible ink with a white one-pixel margin")
    x_ink = 255 - observed.astype(np.int64).ravel()
    peak = int(x_ink.max())
    # Exposure alpha is in units of source ink. Keep four times the
    # endpoints to avoid rounding, including at saturation.
    lo, hi = 2 * peak, min(1020, 5 * peak)
    shapes = []
    records = []
    for face in FACES:
        base = np.pad(np.rint(255 * stretch(typeset(glyph, face), w, h)).astype(np.uint8), 1)
        shapes.append({"face": face, "ink": _encode(base)})
        for name, view in zip(PROBES, _views(base), strict=True):
            t = view.astype(np.int64).ravel()
            # Sign of SSE(blank) - SSE(mark) at maximum exposure.
            capacity = 2040 * x_ink * t
            initial = int(capacity.sum() - hi * (t @ t))
            order = np.argsort(-capacity, kind="stable")
            cumulative = np.cumsum(capacity[order])
            n = 0 if initial <= 0 else int(np.searchsorted(cumulative, initial)) + 1
            leftover = initial - int(cumulative[n - 1]) if n else initial
            records.append((n, initial, face, name, leftover, order[:n]))
    k, margin, face, probe, after, indices = min(records, key=lambda item: item[:4])
    changes = [[int(i % (w + 2)) + x - 1, int(i // (w + 2)) + y - 1] for i in indices]
    return {
        "schema": "inkproof.mark/1",
        "box": frame,
        "mark_box": list(box),
        "glyph": glyph,
        "source": _encode(observed),
        "source_sha256": sha256(observed.tobytes()).hexdigest(),
        "stamps": shapes,
        "exposure_times_four": [lo, hi],
        "vertices": len(records),
        "minimum_erased": k,
        "all_prefer_ink": k > 0,
        "reversal": {
            "face": face,
            "probe": probe,
            "erase": changes,
            "before": margin,
            "after": after,
        },
    }


def _shape(mark, x, y):
    lft, top, r, b = mark.rect
    return (mark.kind, (lft + x, top + y, r + x, b + y), mark.faint)


def at_margin(gray, box, claim):
    """Find a single omitted edge mark revealed by changing only white padding.

    Require every original slot to retain its shape class and coordinates.
    Never use a neighboring box to infer a transcription. The proposed
    insertion identifies the challenged gap only, leaving every digit open.
    """
    x, y, r, b = box
    if (
        min(x, y, gray.shape[1] - r, gray.shape[0] - b) < 1
        or b - y < 12
        or (r - x) * (b - y) > 65536
        or not claim
        or not any(c in DIGITS for c in claim)
    ):
        return None
    frame = _frame(gray, box)
    big = _cut(gray, frame)
    if not _white(big):
        return None
    patch = big[1:-1, 1:-1]
    # If every boundary pixel is either white or full black, no partial
    # component of the requested type can meet a boundary.
    edge = np.concatenate((patch[0], patch[-1], patch[:, 0], patch[:, -1]))
    if not ((edge > 0) & (edge < 255)).any():
        return None
    inner, outer = segment(patch), segment(big)
    if (
        inner.paper != 255
        or outer.paper != 255
        or inner.dark != outer.dark
        or len(inner.marks) != len(claim)
        or len(outer.marks) != len(claim) + 1
    ):
        return None
    if any(
        m.kind != ("digit" if c in DIGITS else c) for c, m in zip(claim, inner.marks, strict=True)
    ):
        return None
    old = [_shape(m, x, y) for m in inner.marks]
    new = [_shape(m, x - 1, y - 1) for m in outer.marks]
    additions = [i for i, m in enumerate(new) if m[2] and new[:i] + new[i + 1 :] == old]
    if len(additions) != 1:
        return None
    i = additions[0]
    glyph, mark, _ = new[i]
    a, c, u, d = mark
    if not (x <= a < u <= r and y <= c < d <= b and (a == x or u == r or c == y or d == b)):
        return None
    if min(u - a, d - c) < 2 or max(u - a, d - c) > 64 or glyph not in SYMBOLS:
        return None
    if not _white(_cut(gray, _frame(gray, mark))):
        return None
    return {
        "kind": "margin",
        "box": frame,
        "slot": i,
        "alternative": claim[:i] + glyph + claim[i:],
        "white_pixels": int(big.size - patch.size),
        "test": mark_certificate(gray, mark, glyph),
    }
