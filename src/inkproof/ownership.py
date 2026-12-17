"""Withdraw local layout support when it depends on ink in overlapping boxes."""

from __future__ import annotations

import cv2
import numpy as np

from .layout import _Box, _cell, _index, _order, inspect_layout


def _overlaps(boxes, needed):
    """Yield crop-local masks. Check every submitted box, including unreferenced words."""
    if not needed:
        return
    bounds = list(boxes.values())
    left, top, right, bottom = np.asarray(bounds).T
    for i, (key, b) in enumerate(boxes.items()):
        if key not in needed:
            continue
        peers = (left < b.x1) & (right > b.x0) & (top < b.y1) & (bottom > b.y0)
        peers[i] = False
        if not peers.any():
            continue
        shared = np.zeros((b.h, b.w), dtype=bool)
        for j in np.flatnonzero(peers):
            p = bounds[j]
            x0, x1 = max(b.x0, p.x0), min(b.x1, p.x1)
            y0, y1 = max(b.y0, p.y0), min(b.y1, p.y1)
            shared[y0 - b.y0 : y1 - b.y0, x0 - b.x0 : x1 - b.x0] = True
            if x1 - x0 == b.w and y1 - y0 == b.h:
                break
        yield key, b, shared


def _core(mask, b):
    """Apply layout._ink's mass trim and line rejection to the remaining foreground."""
    n = cv2.countNonZero(mask)
    if n < 6:
        return None

    def edges(axis):
        mass = mask.sum(axis=axis).cumsum()
        start, end = mass.searchsorted([n * 0.02, n * 0.98])
        return int(start), int(end) + 1

    x0, x1 = edges(0)
    y0, y1 = edges(1)
    w, h = x1 - x0, y1 - y0
    if w < 2 or h < 4:
        return None
    if n >= 0.85 * w * h and (
        (w >= 0.90 * b.w and h < 0.25 * b.h) or (h >= 0.90 * b.h and w < 0.25 * b.w)
    ):
        return None
    return _Box(b.x0 + x0, b.y0 + y0, b.x0 + x1, b.y0 + y1)


def _exclusive(crop, shared, b):
    # Estimate the threshold on the uncontested sample, then put marks back in place.
    sample = crop[~shared].reshape(-1, 1)
    if sample.size < 6:
        return None
    _, ink = cv2.threshold(sample, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    n = cv2.countNonZero(ink)
    if n < 6 or n > 0.80 * sample.size:
        return None
    paper = cv2.mean(sample, mask=1 - ink)[0]
    if paper < 145 or paper - cv2.mean(sample, mask=ink)[0] < 36:
        return None
    mask = np.zeros_like(crop)
    mask[~shared] = ink.ravel()
    return _core(mask, b)


def _measure(gray, boxes, needed, method):
    measured = {}
    for key, b, shared in _overlaps(boxes, needed):
        crop = b.crop(gray)
        _, ink = cv2.threshold(crop, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        count = int(ink[shared].sum())
        if not count:
            continue
        if method == "exclusive":
            rect = _exclusive(crop, shared, b)
        else:
            # Keep whole strokes that reach an uncontested pixel in this crop.
            size, labels = cv2.connectedComponents(ink, connectivity=8)
            keep = np.zeros(size, dtype=np.uint8)
            keep[labels[~shared]] = 1
            keep[0] = 0
            rect = _core(keep[labels], b)
        measured[key] = (count, rect)
    return measured


def inspect_ownership(gray, words, relations, *, observations=None, method="connected"):
    """Apply a one-way check to supported cell and local order claims.

    Pass the corresponding inspect_layout output in its original order to reuse it.
    Coverage findings are preserved. The default keeps components with at least one
    unshared ink pixel. A line joining neighboring strokes can defeat that check.
    The exclusive method discards all shared pixels in each disputed crop.
    """
    if method not in ("connected", "exclusive"):
        raise ValueError("Ownership method must be connected or exclusive")
    if observations is None:
        observations = inspect_layout(gray, words, relations)
    if (
        not isinstance(gray, np.ndarray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not gray.size
    ):
        raise ValueError("Expected a nonempty H×W grayscale uint8 image")
    boxes, _ = _index(words, gray.shape)
    output = list(observations)
    active = []
    needed = set()
    for i, (rel, obs) in enumerate(zip(relations, output[: len(relations)], strict=True)):
        if (
            rel["kind"] != obs["kind"]
            or list(rel["ids"]) != obs["ids"]
            or (rel["kind"] == "order" and rel.get("axis", "x") != obs["evidence"]["axis"])
        ):
            raise ValueError("Expected matching observations in layout claim order")
        if obs["kind"] in ("cell", "order") and obs["status"] == "supported":
            active.append(i)
            needed.update(obs["ids"])
    measured = _measure(gray, boxes, needed, method)
    for i in active:
        obs = output[i]
        ids, old = obs["ids"], obs["evidence"]
        if not any(key in measured for key in ids):
            continue
        rects = [
            measured[key][1] if key in measured else _Box(*b)
            for key, b in zip(ids, old["ink_boxes"], strict=True)
        ]
        if obs["kind"] == "order":
            status, reason, details = _order(rects, old["axis"])
        elif None in rects:
            status, reason, details = "abstain", "Too little distinct ink remains.", {}
        else:
            status, reason, details = _cell(*rects)
        if status == "supported":
            continue
        output[i] = {
            **obs,
            "status": "abstain",
            "reason": "The original support depends on ink covered by another box.",
            "evidence": {
                "basis": "ink_geometry",
                "ink_boxes": [list(r) if r is not None else None for r in rects],
                "ownership": {
                    "method": method,
                    "original_status": "supported",
                    "remeasured_status": status,
                    "remeasured_reason": reason,
                    "shared_ink_pixels": [measured[k][0] if k in measured else 0 for k in ids],
                },
                **details,
            },
        }
    return output
