"""Locked contrasts between visible ink, the same rules on boxes and simple geometry."""

from __future__ import annotations

from math import ceil, floor
from statistics import median

import pypdfium2 as pdf

from .cases import SCALE, sha

METHODS = ("ink", "boxes", "simple")
PAIRS = {"column_slip": (0, 1), "row_slip": (0, 2), "order_x": (3, 4), "order_y": (5, 6)}
STATUS = {"supported": "s", "flag": "f", "abstain": "a"}


def pad(token, box, width, height):
    x0, y0, x1, y1 = box
    amount = (y1 - y0 + 1) // 2
    bits = int(sha(f"pad/{token}".encode())[:2], 16)
    if bits & 1:
        x1 = min(width, x1 + amount)
    else:
        x0 = max(0, x0 - amount)
    if bits & 2:
        y1 = min(height, y1 + amount)
    else:
        y0 = max(0, y0 - amount)
    return x0, y0, x1, y1


def relations(cross):
    center, left, up, right, down = cross
    for value in (center, right, down):
        yield {"kind": "cell", "ids": [value, left, up]}
    for axis, second in (("x", right), ("y", down)):
        for ids in ([center, second], [second, center]):
            yield {"kind": "order", "axis": axis, "ids": ids}


def controls(layout, boxes, relation):
    """No images or XML metadata. Reuse the fixed decision functions for the ablation."""
    rects = [boxes[token] for token in relation["ids"]]
    if relation["kind"] == "cell":
        value, row, col = rects
        decision = layout._cell(*rects)[0]
        row_overlap = min(value.y1, row.y1) > max(value.y0, row.y0)
        col_overlap = min(value.x1, col.x1) > max(value.x0, col.x0)
        simple = row_overlap and col_overlap
    else:
        axis = relation["axis"]
        decision = layout._order(rects, axis)[0]
        a, b = rects
        simple = a.cx < b.cx if axis == "x" else a.cy < b.cy
    return STATUS[decision], "s" if simple else "f"


def words(boxes):
    # Stand-in text only indicates a covered box. Opaque IDs break XML ordering.
    return [{"id": t, "text": "x", "box": boxes[t]} for t in sorted(boxes)]


def structural(layout, image, region, padded):
    height, width = image.shape
    boxes = {
        t: layout._Box(*(pad(t, box, width, height) if padded else box))
        for t, box in region.boxes.items()
    }
    claims = [rel for cross in region.crosses for rel in relations(cross)]
    evidence = layout.inspect_layout(image, words(boxes), claims)
    codes = {method: [] for method in METHODS}
    for rel, obs in zip(claims, evidence, strict=True):
        raw, simple = controls(layout, boxes, rel)
        codes["ink"].append(STATUS[obs["status"]])
        codes["boxes"].append(raw)
        codes["simple"].append(simple)
    return [
        {method: "".join(seq[i : i + 7]) for method, seq in codes.items()}
        for i in range(0, len(claims), 7)
    ]


def gaps(boxes, width, height):
    """Estimate missing slots using only the remaining rectangles in a table crop."""
    h = median(b.h for b in boxes)
    rows = []
    for b in sorted(boxes, key=lambda a: (a.cy, a)):
        if b.h > 2 * h:
            continue
        if not rows or b.cy - rows[-1][0].cy > h / 2:
            rows.append([])
        rows[-1].append(b)

    def match(a, b):
        delta = min(abs(a.x0 - b.x0), abs(a.cx - b.cx), abs(a.x1 - b.x1))
        return delta, abs(a.cx - b.cx), b

    proposals = set()
    for upper, middle, lower in zip(rows, rows[1:], rows[2:], strict=False):
        y = median(b.cy for b in middle)
        for a in upper:
            offset, _, b = min(match(a, item) for item in lower)
            if offset > h / 2:
                continue
            x = (a.cx + b.cx) / 2
            if not any(q.x1 <= x for q in middle) or not any(q.x0 > x for q in middle):
                continue
            if any(q.x0 <= x < q.x1 and q.y0 <= y < q.y1 for q in boxes):
                continue
            proposals.add(
                (
                    max(0, floor((a.x0 + b.x0) / 2)),
                    max(0, floor(y - h / 2)),
                    min(width, ceil((a.x1 + b.x1) / 2)),
                    min(height, ceil(y + h / 2)),
                )
            )
    return sorted(proposals)


def overlaps(box, target):
    """Integer half-open rectangle IoU >= 0.50."""
    x0, y0, x1, y1 = box
    w = max(0, min(x1, target.x1) - max(x0, target.x0))
    h = max(0, min(y1, target.y1) - max(y0, target.y0))
    intersection = w * h
    union = (x1 - x0) * (y1 - y0) + target.w * target.h - intersection
    return 2 * intersection >= union


def coverage(layout, crop, boxes):
    observations = layout.inspect_layout(crop, words(boxes), [], coverage=True)
    residual = [o for o in observations if o["kind"] == "unclaimed"]
    return {
        "ink": (
            [o["box"] for o in residual if o["status"] == "flag"],
            any(o["status"] == "abstain" for o in residual),
        ),
        "gaps": (gaps(list(boxes.values()), crop.shape[1], crop.shape[0]), False),
    }


def omitted(layout, image, region):
    # Fix the frame before deletion. The two methods see only the supplied rectangles.
    x0 = min(b[0] for b in region.boxes.values())
    y0 = min(b[1] for b in region.boxes.values())
    x1 = max(b[2] for b in region.boxes.values())
    y1 = max(b[3] for b in region.boxes.values())
    crop = image[y0:y1, x0:x1]
    boxes = {
        token: layout._Box(left - x0, top - y0, right - x0, bottom - y0)
        for token, (left, top, right, bottom) in region.boxes.items()
    }
    token = region.crosses[0][0]
    target = boxes[token]
    results = {}
    for condition in ("complete", "deleted"):
        if condition == "deleted":
            del boxes[token]
        results[condition] = {
            method: {
                "flags": len(proposals),
                "localized": sum(overlaps(b, target) for b in proposals),
                "abstained": abstained,
            }
            for method, (proposals, abstained) in coverage(layout, crop, boxes).items()
        }
    return {"table": region.key, "center": token, **results}


def measure(layout, regions):
    claims, omissions = [], []
    for region in regions:
        with pdf.PdfDocument(region.path) as document:
            page = document[region.page - 1]
            try:
                bitmap = page.render(scale=SCALE, grayscale=True)
                try:
                    image = bitmap.to_numpy().copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
        source = structural(layout, image, region, False)
        stress = structural(layout, image, region, True)
        for cross, clean, padded in zip(region.crosses, source, stress, strict=True):
            claims.append(
                {"table": region.key, "center": cross[0], "source": clean, "padded": padded}
            )
        omissions.append(omitted(layout, image, region))
    return claims, omissions
