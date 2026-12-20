"""Stress a location claim by letting uncertain border strokes belong elsewhere.

A pixel in an admitted region can be attributed to the field or to unrelated
ink on top of it. Every subset is permitted. Rival layouts can re-fit from
scratch. No component is removed from the original image.
"""

from __future__ import annotations

from hashlib import sha256

import cv2
import numpy as np

from .exposure import tonal_band
from .leading import _best
from .positions import _contrast, _fill, _solutions, _zones

VERSION = "inkproof.ownership-envelope/1"


def _depths(possible):
    """Clearance to the nearest edge of each eight-connected ink component."""
    h, w = possible.shape
    _, labels, stats, _ = cv2.connectedComponentsWithStats(possible.astype(np.uint8), 8)
    x, y, ww, hh, _ = stats.T
    value = np.minimum.reduce([x, y, w - ww - x, h - hh - y])
    value[0] = max(h, w)
    return value[labels]


def _trials(dark, possible, frame, n, k):
    trials = []
    valid = []
    for j, score, spans in _solutions(dark, possible, frame, n):
        trials.append(dict(position=j, distance=score, spans=spans))
        if score is not None and score <= k:
            valid.append(j)
    return dict(compatible=valid, trials=trials)


def _change(dark, possible, frame, slot, admit, trial):
    m = _fill(possible, frame, trial["spans"], slot)
    released = dark & ~m & admit
    cost = int(((dark & ~m & ~admit) | (m & ~possible)).sum())
    if cost != trial["distance"]:
        raise ArithmeticError("No attaining assignment")
    return [[int(x), int(y)] for y, x in np.argwhere(released)]


def border_envelope(
    gray, digits, *, budget=2, style="baseline", levels=None, pale=False, rim=1, detail=True
):
    """Consider any attribution of possible ink connected to a border band.

    A site assigned away is recorded as paper before applying the mismatch budget. The union of feasible
    placements across all assignments has an exact single-pass computation.
    Exclusion under all assignments does not imply a fit under each one.
    Separately test both endpoints, keeping the same registration.
    """
    if (
        not isinstance(gray, np.ndarray)
        or np.ma.isMaskedArray(gray)
        or gray.dtype != np.uint8
        or gray.ndim != 2
        or not 0 < gray.size <= 32768
        or gray.shape[0] > 160
        or gray.shape[1] > 512
    ):
        raise ValueError("Use a grayscale array up to 512 × 160 and 32,768 samples")
    if (
        type(digits) is not int
        or not 1 <= digits <= 20
        or type(budget) is not int
        or not 0 <= budget <= 32768
        or type(rim) is not int
        or not 0 <= rim <= 512
        or type(pale) is not bool
        or type(detail) is not bool
        or style not in ("raised", "baseline")
    ):
        raise ValueError("Check digit count, style, budget and border width")
    if levels is not None and (
        pale
        or not isinstance(levels, (list, tuple))
        or len(levels) != 2
        or not all(type(v) is int for v in levels)
        or not 0 <= levels[0] < levels[1] <= 255
    ):
        raise ValueError("Choose pale paper or explicit ordered levels")
    gray = np.asarray(gray)
    h, w = gray.shape
    if levels is None:
        levels = (tonal_band(gray) if pale else None) or _contrast(gray)
    record = dict(
        schema=VERSION,
        status="abstain",
        position=None,
        sha256=sha256(gray.tobytes()).hexdigest(),
        digits=digits,
        budget=budget,
        style=style,
        size=[w, h],
        rim=rim,
        levels=list(levels) if levels else None,
    )
    if not levels:
        return dict(record, reason="contrast")
    dark = gray <= levels[0]
    possible = gray < levels[1]
    frame = _zones(dark, style)
    if not frame:
        return dict(record, reason="height")
    vulnerable = possible & (_depths(possible) < rim)
    sure = dark & ~vulnerable
    full = _trials(dark, possible, frame, digits, budget)
    any_owner = _trials(sure, possible, frame, digits, budget)
    removed = _trials(sure, possible & ~vulnerable, frame, digits, budget)
    row_band = frame["body"]
    distances = [
        _best(a, b, row_band)[0]
        for a, b in ((dark, ~possible), (sure, ~possible), (sure, ~possible | vulnerable))
    ]
    if detail:
        for trial in any_owner["trials"]:
            if trial["distance"] is not None:
                trial["released"] = _change(
                    dark, possible, frame, trial["position"], vulnerable, trial
                )
    record.update(
        zones=frame,
        affected_ink=int((dark & vulnerable).sum()),
        affected_possible=int(vulnerable.sum()),
        full=full,
        envelope=any_owner,
        removed=removed,
        first=dict(full=distances[0], envelope=distances[1], removed=distances[2]),
    )
    if not full["compatible"]:
        record["reason"] = "original_outside"
    elif len(full["compatible"]) > 1:
        record["reason"] = "ambiguous"
    elif len(any_owner["compatible"]) > 1:
        record["reason"] = "depends_on_ownership"
    elif not removed["compatible"]:
        record["reason"] = "removal_outside"
    else:
        record.update(
            status="unique",
            reason="same_position_whenever_feasible",
            position=any_owner["compatible"][0],
        )
    return record
