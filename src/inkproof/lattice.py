"""Predict one point in a completely withheld table cell.

The derived record is conditional on supplied cell coordinates. It does
not consume the original reading, the hidden word image or any value from
the surrounding cells. All donor discovery uses exterior source regions.
"""

from __future__ import annotations

import hashlib
from base64 import b64encode

import cv2
import numpy as np

from .points import MINIMUM, Forecaster, Prediction, Slot, _disjoint, _intercept
from .report import digest
from .source import load


def _center(mark, axis):
    return (mark[axis] + mark[axis + 2]) / 2


def _line(donors, axis, at, scale):
    along = np.array([_center(d.mark, axis) - at for d in donors])
    across = np.array([_center(d.mark, 1 - axis) for d in donors])
    return _intercept(along, across, scale)


def _cross(row, column, box, scale):
    # Alternating evaluations converge to the two straight lines' intersection.
    # Their slopes have absolute value <=.04. After three steps, residual
    # coordinate error is far below the renderer's 1/32 pixel quantization.
    cx = _center(box, 0)
    for _ in range(3):
        cy = _line(row, 0, cx, scale)
        if cy is None:
            return None
        cx = _line(column, 1, cy, scale)
        if cx is None:
            return None
    return cx, cy


def _stamp(group, cx, cy, box):
    x, y, r, b = box
    items = []
    for d in group:
        dx = cx - x - (_center(d.mark, 0) - d.slot.box[0])
        dy = cy - y - (_center(d.mark, 1) - d.slot.box[1])
        matrix = np.asarray([[1, 0, dx], [0, 1, dy]], np.float32)
        items.append(cv2.warpAffine(d.ink, matrix, (r - x, b - y), flags=cv2.INTER_LINEAR))
    return np.mean(items, axis=0)


def _neighborhood(exterior, box):
    x, y, r, b = box
    span = b - y
    if span < 10 or r - x < 8 or span * (r - x) > 65536:
        return None
    row = []
    column = []
    seen = set()
    candidates = []
    for m in exterior:
        if not _disjoint(m.slot.field, box):
            continue
        if not 0.55 * span < m.slot.box[3] - m.slot.box[1] < 1.6 * span:
            continue
        cx, cy = _center(m.mark, 0), _center(m.mark, 1)
        dx, dy = abs(cx - _center(box, 0)), abs(cy - _center(box, 1))
        if y <= cy < b and dx <= 45 * span:
            candidates.append((dx, 0, m))
        elif x <= cx < r and dy <= 30 * span:
            candidates.append((dy, 1, m))
    for _, kind, m in sorted(candidates, key=lambda t: (t[0], t[1], t[2].mark)):
        target = (row, column)[kind]
        if len(target) >= 16 or m.fingerprint in seen:
            continue
        if any(not _disjoint(d.slot.field, m.slot.field) for d in (*row, *column)):
            continue
        seen.add(m.fingerprint)
        target.append(m)
    if min(len(row), len(column)) < MINIMUM:
        return None
    high = sum(d.shape == "·" for d in column)
    label = "·" if high > len(column) / 2 else "."
    if any(sum(d.shape == label for d in group) < len(group) * 0.8 for group in (row, column)):
        return None
    row = sorted((m for m in row if m.shape == label), key=lambda m: m.mark[0])
    column = sorted((m for m in column if m.shape == label), key=lambda m: m.mark[1])
    if min(len(row), len(column)) < MINIMUM:
        return None
    return row, column


def forecast(key, box, exterior):
    """The complete fit depends only on the nominated rectangle and exterior marks."""
    groups = _neighborhood(exterior, box)
    if not groups:
        return None
    row, col = groups
    scale = int(round(float(np.median([d.slot.height for d in row + col]))))
    points = [_cross(row[k::2], col[k::2], box, scale) for k in (0, 1)]
    if any(point is None for point in points):
        return None
    xx, yy = zip(*points, strict=True)
    if max(abs(xx[0] - xx[1]), abs(yy[0] - yy[1])) > 0.16 * scale:
        return None
    x, y, r, b = box
    left = max(x, round(np.mean(xx) - 0.25 * scale))
    right = min(r, round(np.mean(xx) + 0.25 * scale))
    if right - left < 4 or min(yy) < y or max(yy) >= b:
        return None
    counts = {}
    for d in col:
        pair = (d.slot.index, d.slot.length)
        counts[pair] = counts.get(pair, 0) + 1
    index, n = max(counts, key=counts.get)
    if counts[(index, n)] < len(col) * 0.70:
        return None
    dark = round(float(np.median([a.slot.dark for a in row + col])))
    paper = round(float(np.median([a.slot.paper for a in row + col])))
    if paper - dark < 35:
        return None
    slot = Slot(key, tuple(box), (left, y, right, b), index, n, scale, dark, paper)
    stamps = [_stamp(row[q::2] + col[q::2], xx[q], yy[q], slot.box) for q in (0, 1)]
    return Prediction(slot, row, tuple(stamps), tuple(yy), tuple(xx), tuple(col))


def as_record(prediction, page=1):
    """Record what was fixed before unmasking, including a digest of the stamps."""
    if prediction is None:
        return {"schema": "inkproof.forecast/1", "status": "abstain"}
    p = prediction

    def sources(items):
        return [
            {
                "page": page,
                "id": d.slot.key,
                "box": list(d.mark),
                "field": list(d.slot.field),
                "split": k % 2,
                "patch_sha256": d.fingerprint.hex(),
            }
            for k, d in enumerate(items)
        ]

    info = {
        "schema": "inkproof.forecast/1",
        "status": "predicted",
        "page": page,
        "id": p.slot.key,
        "field": list(p.slot.field),
        "box": list(p.slot.box),
        "paper": p.slot.paper,
        "dark": p.slot.dark,
        "height": p.slot.height,
        "digit_count": p.slot.length,
        "after_digits": p.slot.index,
        "glyph": p.donors[0].shape,
        "x": list(p.line_x),
        "y": list(p.line_y),
        "row": sources(p.donors),
        "column": sources(p.columns),
        "half_ink": [
            b64encode(np.asarray(h, dtype="<f4").tobytes()).decode("ascii") for h in p.halves
        ],
    }
    info["sha256"] = digest(info)
    return info


def predict_mark(source, boxes, target, *, page=1, dpi=180):
    """Forecast punctuation, without inspecting the target or any overlapping field.

    boxes maps IDs to [left, top, right, bottom] integer pixel rectangles.
    The corresponding page number is one-based. No strings are requested.
    """
    images, _, _ = load(source, dpi=dpi, pages=[page])
    gray = images[0].gray.copy()
    if not isinstance(boxes, dict) or target not in boxes or len(boxes) > 4000:
        raise ValueError("Supply up to 4,000 named boxes including the target")
    for k, bounds in boxes.items():
        if (
            not isinstance(k, str)
            or not isinstance(bounds, (list, tuple))
            or len(bounds) != 4
            or not all(type(i) is int for i in bounds)
        ):
            raise ValueError("Expected named integer boxes")
        x, y, r, b = bounds
        if not 0 <= x < r <= gray.shape[1] or not 0 <= y < b <= gray.shape[0]:
            raise ValueError("Box outside image")
    box = boxes[target]
    x, y, r, b = box
    gray[y:b, x:r] = 255
    visible = [(k, s) for k, s in boxes.items() if _disjoint(s, box)]
    predictions = Forecaster(gray, visible)
    record = as_record(forecast(target, box, predictions.marks), page)
    record["masked_page_sha256"] = hashlib.sha256(gray.tobytes()).hexdigest()
    return record
