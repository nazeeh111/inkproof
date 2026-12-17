"""Local, falsifiable layout checks on an upright, dark-on-light page.

These checks never infer a global reading order or the meaning of a symbol.
An observation's basis identifies which inputs can actually support it.
See docs/layout.md for the claim language, thresholds and exclusions.
"""

from __future__ import annotations

from itertools import pairwise
from math import hypot
from typing import NamedTuple

import cv2
import numpy as np


class _Box(NamedTuple):
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def w(self):
        return self.x1 - self.x0

    @property
    def h(self):
        return self.y1 - self.y0

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2

    def crop(self, gray):
        return gray[self.y0 : self.y1, self.x0 : self.x1]


def _union(boxes):
    return _Box(
        min(b.x0 for b in boxes),
        min(b.y0 for b in boxes),
        max(b.x1 for b in boxes),
        max(b.y1 for b in boxes),
    )


def _index(words, shape):
    height, width = shape
    boxes, texts = {}, {}
    for word in words:
        if not isinstance(word, dict) or not {"id", "text", "box"} <= word.keys():
            raise ValueError("Every word must have an id, text and box")
        key, text, box = (word.get(field) for field in ("id", "text", "box"))
        if not isinstance(key, str) or not key or key in boxes or not isinstance(text, str):
            raise ValueError("Each word needs a unique nonempty id and a text string")
        if (
            not isinstance(box, (list, tuple))
            or len(box) != 4
            or any(isinstance(x, bool) or not isinstance(x, (int, np.integer)) for x in box)
        ):
            raise ValueError(f"Expected four integer coordinates for {key!r}")
        rect = _Box(*map(int, box))
        if not (0 <= rect.x0 < rect.x1 <= width and 0 <= rect.y0 < rect.y1 <= height):
            raise ValueError(f"Box for {key!r} is empty or outside the page")
        boxes[key], texts[key] = rect, text
    return boxes, texts


def _observation(kind, status, ids, box, reason, basis, **details):
    return {
        "kind": kind,
        "status": status,
        "ids": list(ids),
        "box": list(box),
        "reason": reason,
        "evidence": {"basis": basis, **details},
    }


def _ink(gray, box):
    """Measure the core of the local ink, trimming isolated edge noise by mass."""
    crop = box.crop(gray)
    if box.w < 2 or box.h < 4:
        return None
    _, mask = cv2.threshold(crop, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    count = cv2.countNonZero(mask)
    if count < 6 or count > 0.80 * crop.size:
        return None
    paper = cv2.mean(crop, mask=1 - mask)[0]
    if paper < 145 or paper - cv2.mean(crop, mask=mask)[0] < 36:
        return None

    def edges(axis):
        mass = cv2.reduce(mask, axis, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel().cumsum()
        return (
            int(np.searchsorted(mass, count * 0.02)),
            int(np.searchsorted(mass, count * 0.98)) + 1,
        )

    x0, x1 = edges(0)
    y0, y1 = edges(1)
    width, height = x1 - x0, y1 - y0
    if width < 2 or height < 4:
        return None
    # A thin, solid stroke cutting through the crop can be a grid line.
    if count >= 0.85 * width * height and (
        (width >= 0.90 * box.w and height < 0.25 * box.h)
        or (height >= 0.90 * box.h and width < 0.25 * box.w)
    ):
        return None
    return _Box(box.x0 + x0, box.y0 + y0, box.x0 + x1, box.y0 + y1)


def _column_offset(a, b):
    # Numeric columns are frequently flush right. Test all three common alignments.
    return min(abs(a.cx - b.cx), abs(a.x0 - b.x0), abs(a.x1 - b.x1))


def _order(rects, axis):
    reversed_pairs, unclear = [], []
    for i, (a, b) in enumerate(pairwise(rects)):
        if a is None or b is None:
            unclear.append(i)
            continue
        if axis == "x":
            along, size, offset = b.cx - a.cx, (a.w + b.w) / 2, abs(a.cy - b.cy)
        else:
            along, size, offset = b.cy - a.cy, (a.h + b.h) / 2, _column_offset(a, b)
        if offset > 0.45 * max(a.h, b.h) or abs(along) < 0.90 * size:
            unclear.append(i)
        elif along < 0:
            reversed_pairs.append(i)
    evidence = {
        "axis": axis,
        "reversed_pairs": reversed_pairs,
        "unclear_pairs": unclear,
    }
    if reversed_pairs:
        return "flag", "A neighboring pair appears in reverse order.", evidence
    if unclear:
        return (
            "abstain",
            "Some neighbors lack distinct ink on a common row or column.",
            evidence,
        )
    return "supported", "The ink follows the requested local order.", evidence


def _cell(value, row, column):
    y_shift = abs(value.cy - row.cy)
    x_shift = _column_offset(value, column)
    gap = max(value.x0 - column.x1, column.x0 - value.x1)
    evidence = {"row_offset_px": y_shift, "column_offset_px": x_shift}
    h = max(value.h, row.h)
    if y_shift >= h:
        return "flag", "The value is on a different row from its anchor.", evidence
    if gap > 0.35 * max(value.h, column.h):
        return "flag", "The value is outside the anchored column.", evidence
    if (
        y_shift > 0.40 * h
        or x_shift > 0.5 * max(value.h, column.h)
        or abs(value.cx - row.cx) < 0.45 * (value.w + row.w)
        or abs(value.cy - column.cy) < 0.45 * (value.h + column.h)
        or max(column.w, value.w) > 4 * min(column.w, value.w)
    ):
        return "abstain", "The row or column alignment is ambiguous.", evidence
    return "supported", "The ink aligns with the specified row and column.", evidence


def _script(base, operand, position):
    """Classify visible height relationships independently of the characters."""
    rise = (base.y1 - operand.y1) / base.h
    shift = (base.cy - operand.cy) / base.h
    ratio = operand.h / base.h
    gap = (operand.x0 - base.x1) / base.h
    observed = None
    if base.h >= 8 and -0.15 <= gap <= 0.90 and 0.25 <= ratio <= 1.30:
        if 0.30 <= rise <= 1.15 and shift >= 0.16 and ratio <= 1.05:
            observed = "super"
        elif -0.75 <= rise <= -0.16 and shift <= -0.20 and ratio <= 1.05:
            observed = "sub"
        elif abs(rise) <= 0.12 and abs(shift) <= 0.18 and ratio >= 0.70:
            observed = "baseline"
    evidence = {
        "position": position,
        "observed": observed,
        "rise_px": base.y1 - operand.y1,
        "height_ratio": round(ratio, 4),
        "gap_px": operand.x0 - base.x1,
    }
    if observed is None:
        return "abstain", "The operand has no clear local script position.", evidence
    if observed != position:
        return "flag", "The operand sits at a different height than claimed.", evidence
    return (
        "supported",
        "The operand height agrees with the requested position.",
        evidence,
    )


def _link(gray, a, b):
    """Test an exposed straight connector between node boxes, without tracing a graph."""
    dx, dy = b.cx - a.cx, b.cy - a.cy
    distance = hypot(dx, dy)
    if not distance:
        return "abstain", "The node centers coincide.", {}
    ux, uy = dx / distance, dy / distance

    def edge(box):
        return 0.5 / max(abs(ux) / box.w, abs(uy) / box.h)

    start, stop = edge(a) + 1, distance - edge(b) - 1
    if stop - start < 12:
        return "abstain", "Too little space is exposed between the nodes.", {}
    half = int(np.clip(round(min(a.h, b.h) * 0.08), 1, 4))
    radius = 3 * half + 2
    # Traverse each column (or each row for steep slopes) only once. Rounding
    # independently on both axes can jump over a one-pixel diagonal stroke.
    horizontal = abs(ux) >= abs(uy)
    major = max(abs(ux), abs(uy))
    steps = np.linspace(start, stop, int((stop - start) * major) + 1)

    def corridor(node, t, width):
        d = np.arange(-width, width + 1)[:, None]
        x = np.floor(node.cx + ux * t).astype(int) + (0 if horizontal else 1) * d
        y = np.floor(node.cy + uy * t).astype(int) + (1 if horizontal else 0) * d
        return x, y

    x, y = corridor(a, steps, radius)
    if x.min() < 0 or y.min() < 0 or x.max() >= gray.shape[1] or y.max() >= gray.shape[0]:
        return "abstain", "The connector corridor runs off the page.", {}
    strip = gray[y, x]
    side = strip[np.abs(np.arange(-radius, radius + 1)) > 2 * half]
    center = strip[radius - half : radius + half + 1]
    paper = float(np.percentile(side, 80))
    dark = center.min(axis=0) < paper - 45
    side_rate = float(np.mean(side < paper - 45))
    rate = float(np.mean(dark))
    barriers = np.flatnonzero(np.r_[True, dark, True])
    longest_gap = int(np.max(np.diff(barriers))) - 1
    evidence = {
        "segment": [[int(x[radius, i]), int(y[radius, i])] for i in (0, -1)],
        "half_width_px": half,
        "scan_axis": "x" if horizontal else "y",
        "ink_fraction": round(rate, 4),
        "flank_fraction": round(side_rate, 4),
        "longest_gap_px": longest_gap,
    }
    if paper < 165 or side_rate > 0.10:
        return (
            "abstain",
            "Background clutter obscures the connector corridor.",
            evidence,
        )
    if rate >= 0.88 and longest_gap <= max(2, 0.08 * len(steps)):
        # A line running straight through both nodes could be a table rule.
        beyond = []
        for node, sign in ((a, -1), (b, 1)):
            t = sign * (edge(node) + np.arange(2, 2 + max(6, node.h // 2)))
            xx, yy = corridor(node, t, half)
            valid = ((xx >= 0) & (xx < gray.shape[1]) & (yy >= 0) & (yy < gray.shape[0])).all(0)
            if valid.sum() >= 5:
                beyond.append(float(np.mean(gray[yy[:, valid], xx[:, valid]].min(0) < paper - 45)))
            else:
                beyond.append(None)
        evidence["extension_fraction"] = beyond
        if all(p is not None and p > 0.70 for p in beyond):
            return "abstain", "The same stroke continues beyond both nodes.", evidence
        return (
            "supported",
            "A near-continuous dark stroke joins the node boxes.",
            evidence,
        )
    if rate < 0.02 and float(strip.min()) > paper - 22:
        return "flag", "The straight path between the nodes is visibly blank.", evidence
    return (
        "abstain",
        "A partial or offset stroke cannot establish a straight link.",
        evidence,
    )


def _relation(gray, relation, boxes, texts, measured):
    if not isinstance(relation, dict) or not {"kind", "ids"} <= relation.keys():
        raise ValueError("Each relation must be an object")
    kind, ids = relation.get("kind"), relation.get("ids")
    if kind not in ("order", "cell", "field", "script", "link"):
        raise ValueError(f"Unknown layout relation {kind!r}")
    if (
        not isinstance(ids, (list, tuple))
        or not ids
        or any(not isinstance(key, str) or key not in boxes for key in ids)
        or len(set(ids)) != len(ids)
        or (kind == "order" and len(ids) < 2)
        or (kind == "cell" and len(ids) != 3)
        or (kind in ("script", "link") and len(ids) != 2)
    ):
        raise ValueError(f"Invalid or unknown word ids for {kind!r}")
    regions = [boxes[key] for key in ids]
    box = _union(regions)
    if kind == "field":
        value = relation.get("value")
        if not isinstance(value, str):
            raise ValueError("A field needs a literal string value")
        joined = " ".join(texts[key] for key in ids)
        if joined != value:
            status, reason = "flag", "The field differs from the cited transcription."
        elif not joined.strip():
            status, reason = (
                "abstain",
                "The field and its cited transcription are empty.",
            )
        else:
            status, reason = (
                "supported",
                "The field repeats the cited transcription exactly.",
            )
        return _observation(
            kind,
            status,
            ids,
            box,
            reason,
            "transcript",
            transcription=joined,
            value=value,
        )

    axis, position = relation.get("axis", "x"), relation.get("position")
    if kind == "order" and axis not in ("x", "y"):
        raise ValueError("Local order requires axis x or y")
    if kind == "script" and position not in ("super", "sub", "baseline"):
        raise ValueError("Script position must be super, sub or baseline")
    for key in ids:
        if key not in measured:
            measured[key] = _ink(gray, boxes[key])
    rects = [measured[key] for key in ids]
    if kind == "order":
        status, reason, details = _order(rects, axis)
    elif None in rects:
        status, reason, details = "abstain", "A referenced region lacks clear ink.", {}
    elif kind == "script":
        status, reason, details = _script(*rects, position)
    elif kind == "cell":
        status, reason, details = _cell(*rects)
    else:
        status, reason, details = _link(gray, *regions)
    details["ink_boxes"] = [list(r) if r is not None else None for r in rects]
    return _observation(
        kind,
        status,
        ids,
        box,
        reason,
        "pixels" if kind == "link" else "ink_geometry",
        **details,
    )


def _unclaimed(gray, boxes, nominal):
    """Find groups of glyph-sized components outside supplied boxes."""
    # A histogram yields the page's paper level without sorting a full copy.
    counts = cv2.calcHist([gray], [0], None, [256], [0, 256]).cumsum()
    paper = int(np.searchsorted(counts, 0.85 * gray.size))
    page_box = _Box(0, 0, gray.shape[1], gray.shape[0])
    if paper < 160:
        yield _observation(
            "unclaimed",
            "abstain",
            [],
            page_box,
            "The page lacks a light background.",
            "pixels",
            paper_level=paper,
        )
        return
    level, ink = cv2.threshold(gray, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    if level > paper - 40:
        ink = (gray < paper - 40).astype(np.uint8)
    # Preserve unbroken runs in the original to distinguish long table rules
    # from short strokes, but avoid both morphological passes if fully covered.
    residual = ink.copy()
    pad = max(1, round(0.08 * nominal))
    for box in boxes.values():
        residual[max(0, box.y0 - pad) : box.y1 + pad, max(0, box.x0 - pad) : box.x1 + pad] = 0
    area = cv2.countNonZero(residual)
    if area < 18:
        return
    if area > 0.35 * gray.size:
        yield _observation(
            "unclaimed",
            "abstain",
            [],
            page_box,
            "Dense foreground obscures distinct text clusters.",
            "pixels",
            unclaimed_fraction=round(area / gray.size, 4),
        )
        return
    length = max(28, round(3.5 * nominal))
    for shape in ((1, length), (length, 1)):
        lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones(shape, np.uint8))
        residual[lines != 0] = 0
    if cv2.countNonZero(residual) < 18:
        return
    ink = residual
    stats = cv2.connectedComponentsWithStats(ink, connectivity=8)[2][1:]
    if not len(stats):
        return
    x, y, w, h, n = stats.T
    parts = stats[
        (h >= max(5, nominal * 0.36))
        & (h <= nominal * 1.65)
        & (w >= 2)
        & (w <= h * 2)
        & (n >= 6)
        & (n >= 0.08 * w * h)
        & (n <= 0.94 * w * h)
    ]
    if len(parts) < 3:
        return
    # Join nearby components by their midlines. Tall letters in neighboring
    # rows must not become evidence for one large omitted word.
    midlines = np.zeros_like(ink)
    for x, y, w, h, _ in parts:
        midlines[y + h // 2, x : x + w] = 1
    kernel = np.ones((max(2, round(0.30 * nominal)), max(2, round(0.75 * nominal))), np.uint8)
    labels = cv2.connectedComponents(cv2.dilate(midlines, kernel), connectivity=8)[1]
    groups = {}
    for x, y, w, h, _ in parts.tolist():
        label = labels[y + h // 2, x]
        groups.setdefault(label, []).append(_Box(x, y, x + w, y + h))
    for group in groups.values():
        bounds = _union(group)
        if len(group) < 3 or bounds.w < bounds.h or bounds.h > 1.8 * nominal:
            continue
        yield _observation(
            "unclaimed",
            "flag",
            [],
            bounds,
            "A cluster of ink lies outside all supplied word boxes.",
            "pixels",
            components=len(group),
            nominal_height_px=nominal,
        )


def _coverage(gray, boxes, texts, measured):
    for key, box in boxes.items():
        has_text = bool(texts[key].strip())
        crop = box.crop(gray)
        if key not in measured:
            measured[key] = _ink(gray, box)
        core = measured[key]
        if has_text and core is not None:
            continue
        bright = int(crop.min()) >= 180 and int(np.ptp(crop)) <= 2
        if not has_text and core is not None:
            yield _observation(
                "omission",
                "flag",
                [key],
                box,
                "An empty transcription covers visible ink.",
                "pixels",
                ink_box=list(core),
            )
        elif has_text and bright and box.w >= 3 and box.h >= 6:
            yield _observation(
                "blank",
                "flag",
                [key],
                box,
                "The cited text box contains only light paper.",
                "pixels",
                minimum=int(crop.min()),
                maximum=int(crop.max()),
            )
        elif has_text or not bright:
            yield _observation(
                "blank" if has_text else "omission",
                "abstain",
                [key],
                box,
                "The region is too small or indistinct to assess ink coverage.",
                "pixels",
                minimum=int(crop.min()),
                maximum=int(crop.max()),
            )
    # Extractor padding can dwarf the actual type. Estimate scale from marks.
    heights = [core.h for core in measured.values() if core is not None and core.h >= 5]
    nominal = int(np.clip(np.median(heights) if heights else 20, 6, 160))
    yield from _unclaimed(gray, boxes, nominal)


def inspect_layout(
    gray: np.ndarray,
    words: list[dict],
    relations: list[dict],
    *,
    coverage: bool = False,
) -> list[dict]:
    """Evaluate supplied layout relations and optionally screen for missing coverage.

    Coordinates are exclusive XYXY pixels from the top left. Each valid relation
    yields one observation in input order. The optional coverage screen adds
    concerns, never a certificate of completeness. Invalid inputs raise ValueError.
    """
    if (
        not isinstance(gray, np.ndarray)
        or gray.dtype != np.uint8
        or gray.ndim != 2
        or not gray.size
    ):
        raise ValueError("Expected a nonempty H×W grayscale uint8 image")
    if not (
        isinstance(words, (list, tuple))
        and isinstance(relations, (list, tuple))
        and isinstance(coverage, bool)
    ):
        raise ValueError("Expected arrays of words and relations and a boolean coverage setting")
    boxes, texts = _index(words, gray.shape)
    measured = {}
    results = [_relation(gray, rel, boxes, texts, measured) for rel in relations]
    if coverage:
        results.extend(_coverage(gray, boxes, texts, measured))
    return results
