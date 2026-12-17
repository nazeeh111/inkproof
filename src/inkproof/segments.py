"""Find possible glyph positions using only marks, never character counts."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import cv2
import numpy as np

from .raster import bounds, normalize, stretch

PH, PW = 28, 18


@dataclass
class Mark:
    rect: tuple[int, int, int, int]
    sample: np.ndarray
    aspect: float
    height: int
    kind: str
    fragile: bool = False
    faint: bool = False
    fingerprint: bytes = b""


@dataclass
class Strip:
    ink: np.ndarray
    paper: int
    dark: int
    marks: list[Mark]
    height: int
    warnings: tuple[str, ...] = ()


def _spans(row):
    ends = np.flatnonzero(np.diff(np.pad(row.astype(np.int8), 1)))
    return [(int(a), int(b)) for a, b in ends.reshape(-1, 2)]


def _parts(ink, mask, height):
    """Allow narrow low-ink cuts through touching digits, mark those cuts."""
    spans = _spans(mask.any(0))
    out = []
    for left, right in spans:
        width = right - left
        if width < height * 0.91:
            out.append((left, right, False))
            continue
        stripe = ink[:, left:right]
        y, x = np.nonzero(mask[:, left:right])
        if not len(y) or y.max() - y.min() < height * 0.7:
            out.append((left, right, False))
            continue
        # A near-empty vertical cut at a stricter threshold is more credible
        # than assigning equal widths based on the length of a transcription.
        proj = stripe.sum(0)
        candidates = _spans((stripe > 0.70).any(0))
        strong = [(a, b) for a, b in candidates if b - a >= height * 0.20]
        cuts = [(a[1] + b[0]) // 2 for a, b in zip(strong, strong[1:], strict=False)]
        if not cuts:
            # Search for low-mass cuts near the regular pitch.
            n = max(2, round(width / (0.72 * height)))
            cuts = []
            for i in range(1, n):
                center = i * width / n
                x0 = max(1, int(center - height * 0.19))
                x1 = min(width, int(center + height * 0.19) + 1)
                if x0 >= x1:
                    continue
                pos = int(np.argmin(proj[x0:x1]) + x0)
                if proj[pos] < height * 0.29:
                    cuts.append(pos)
        breaks = [0, *cuts, width]
        for a, b in zip(breaks, breaks[1:], strict=False):
            if b > a:
                out.append((left + a, left + b, True))
    return out


def segment(gray: np.ndarray) -> Strip:
    ink, paper, dark = normalize(gray)
    if paper - dark < 32 or gray.size < 8:
        return Strip(ink, paper, dark, [], 0, ("low_contrast",))
    mask = ink >= 0.47
    h, w = mask.shape
    warnings = []
    # A continuous rule on an edge may intrude into a supplied table box.
    for m in (mask, mask.T):
        if m.shape[1] < 10:
            continue
        bands = _spans(m.mean(1) > 0.93)
        for start, end in bands:
            if end - start > 0.22 * m.shape[0]:
                continue
            if start <= 0.1 * m.shape[0] or end >= 0.9 * m.shape[0]:
                if m.shape[0] >= 10 and m.shape[1] >= 1.8 * m.shape[0]:
                    m[start:end] = False
                    warnings.append("edge_rule")
    # Remove isolated dust, preserving very small low-set marks.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if count < 2 or count > 512:
        return Strip(ink, paper, dark, [], 0, ("no_text" if count < 2 else "fragmented",))
    sizes = stats[1:, 4]
    largest = int(sizes.max())
    tall = stats[1:, 3][sizes >= max(2, 0.13 * largest)]
    height = max(1, int(np.percentile(tall, 85))) if tall.size else 1
    area = max(1, round(height * height * 0.0035))
    ok = stats[:, 4] >= area
    ok[0] = False
    mask = ok[labels]
    bound = bounds(mask)
    if not bound or height < 3:
        return Strip(ink, paper, dark, [], height, ("too_small",))
    if bound[3] - bound[1] > 1.65 * height:
        warnings.append("multiline")
    if bound[2] - bound[0] > 70 * height:
        warnings.append("wide")
    # Estimate a baseline from full-height components with substantial area.
    bottoms = (stats[:, 1] + stats[:, 3])[ok & (stats[:, 3] >= height * 0.72)]
    if not bottoms.size:
        return Strip(ink, paper, dark, [], height, ("fragmented",))
    baseline = int(np.median(bottoms))
    pieces = _parts(ink, mask, height)
    marks = []
    for left, right, fragile in pieces:
        tight = bounds(mask[:, left:right])
        if not tight:
            continue
        x0, y0, x1, y1 = tight
        x0 += left
        x1 += left
        ww, hh = x1 - x0, y1 - y0
        cut = ink[y0:y1, x0:x1]
        if hh < height * 0.11 and ww <= height * 0.09 and y1 < baseline - height * 0.18:
            continue
        if hh < 0.49 * height:
            if (
                ww >= hh * 1.53
                and ww >= 0.21 * height
                or ww >= 0.29 * height
                and hh <= 0.26 * height
            ):
                kind = "-"
            elif y0 >= baseline - 0.38 * height:
                kind = (
                    ","
                    if (hh > ww * 1.50 and hh >= height * 0.205)
                    or (y1 >= baseline + max(1.8, height * 0.105) and hh > 0.2 * height)
                    else "."
                )
            elif abs((y1 + y0) / 2 - (baseline - 0.48 * height)) <= 0.18 * height:
                kind = "·"
            else:
                kind = "?"
        else:
            kind = "+" if plus_shape(cut, height) else "digit"
        marks.append(Mark((x0, y0, x1, y1), stretch(cut, PW, PH), ww / hh, hh, kind, fragile))
    faint = _faint_marks(ink, marks, height, baseline)
    if faint:
        marks = sorted(marks + faint, key=lambda m: m.rect[0])
    for mark in marks:
        x0, y0, x1, y1 = mark.rect
        patch = gray[y0:y1, x0:x1]
        mark.fingerprint = hashlib.sha256(str(patch.shape).encode() + patch.tobytes()).digest()
    return Strip(ink, paper, dark, marks, height, tuple(sorted(set(warnings))))


def _faint_marks(ink, marks, height, baseline):
    """Look for isolated, low-contrast components away from dark strokes.

    A speck still need not be punctuation. Retain such explanations as
    review-only, with no suggested automatic change.
    """
    if height < 12 or not marks:
        return []
    # Robust estimate of blank-paper fluctuations. A quantile floor avoids
    # calling scanner grain or JPEG ringing a separate decimal point.
    background = ink[ink < 0.23]
    if background.size < 10:
        return []
    med = float(np.median(background))
    mad = float(np.median(np.abs(background - med)))
    threshold = max(0.088, med + 5.5 * max(mad, 0.005))
    if threshold > 0.30:
        return []
    mask = (ink >= threshold).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if n > 512:
        return []
    out = []
    for i in range(1, n):
        x, y, w, h, area = map(int, stats[i])
        if not (
            max(4, 0.009 * height**2) <= area <= 0.20 * height**2
            and 0.065 * height <= h <= 0.97 * height
            and 0.065 * height <= w <= 0.97 * height
        ):
            continue
        if x <= 0 or x + w >= ink.shape[1] or y <= 0 or y + h >= ink.shape[0]:
            continue
        if any(x < m.rect[2] and x + w > m.rect[0] for m in marks):
            continue
        local = ink[y : y + h, x : x + w]
        peak = float(local.max())
        if not (max(0.14, threshold * 1.35) < peak < 0.47):
            continue
        if h > 0.39 * height and w > 0.40 * height and min(w, h) > 0.70 * max(w, h):
            cross = (float(local.mean(0).max()), float(local.mean(1).max()))
            if min(cross) < 0.52 * peak or area < 0.13 * w * h or area > 0.7 * w * h:
                continue
            out.append(
                Mark((x, y, x + w, y + h), stretch(local, PW, PH), w / h, h, "+", False, True)
            )
            continue
        if (
            h > 0.39 * height
            or local.mean() < max(threshold * 0.82, peak * 0.34)
            or area < 0.43 * w * h
        ):
            continue
        if (
            w >= h * 1.8
            and w > height * 0.23
            and abs(y + h / 2 - baseline + 0.41 * height) < 0.21 * height
        ):
            kind = "-"
        elif abs(y + h - baseline) <= 0.16 * height and w <= height * 0.28:
            kind = "," if h > 1.5 * w and h > 0.19 * height else "."
        elif abs(y + h / 2 - baseline + 0.43 * height) < 0.16 * height and w <= height * 0.28:
            kind = "·"
        else:
            continue
        if min(min(abs(x + w - m.rect[0]), abs(x - m.rect[2])) for m in marks) > height * 0.70:
            continue
        out.append(Mark((x, y, x + w, y + h), stretch(local, PW, PH), w / h, h, kind, False, True))
    return out


def plus_shape(cut, height):
    """Check both crossing strokes and leave tall fours to the digit model."""
    h, w = cut.shape
    if not (0.49 * height <= h <= 0.80 * height and 0.70 * h <= w <= 1.4 * h):
        return False
    cx = cut[:, int(w * 0.36) : max(int(w * 0.36) + 1, round(w * 0.64))]
    cy = cut[int(h * 0.36) : max(int(h * 0.36) + 1, round(h * 0.64)), :]
    beams = min(cx.mean(0).max(), cy.mean(1).max())
    k = max(1, round(min(w, h) * 0.23))
    corners = (cut[:k, :k], cut[-k:, :k], cut[:k, -k:], cut[-k:, -k:])
    return bool(beams > 0.6 and sum(v.mean() for v in corners) / 4 < 0.26)
