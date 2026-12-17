"""Predict a small printed mark between digit-sized components on one page.

Discovery sees boxes and grayscale pixels alone. Predictors receive the
neighbor geometry, not the target slot's ink or any transcription. A late
comparison tests only one local difference. A point cannot verify the digits.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass

import cv2
import numpy as np

from .comparison import Pair, compare, gray_ink
from .raster import bounds, normalize, stretch, typeset
from .segments import segment

DIGITS = "0123456789"
SEPARATORS = ".,·-−+°'’\""
Box = tuple[int, int, int, int]
MINIMUM = 6


@dataclass(frozen=True)
class Slot:
    key: str
    field: Box
    box: Box
    index: int
    length: int
    height: int
    dark: int
    paper: int

    @property
    def width(self):
        return self.box[2] - self.box[0]

    @property
    def edge(self):
        return self.index == 0 or self.index == self.length


@dataclass
class Sample:
    slot: Slot
    mark: Box
    shape: str
    fingerprint: bytes
    ink: np.ndarray


@dataclass
class Prediction:
    slot: Slot
    donors: list[Sample]
    halves: tuple[np.ndarray, np.ndarray]
    line_y: tuple[float, float] | None = None
    line_x: tuple[float, float] | None = None
    columns: tuple[Sample, ...] = ()

    @property
    def model(self):
        return (self.halves[0] + self.halves[1]) * 0.5


def _disjoint(a, b):
    return a[0] >= b[2] or b[0] >= a[2] or a[1] >= b[3] or b[1] >= a[3]


def _cut(gray, box):
    x, y, r, b = box
    return gray[y:b, x:r]


def _locate(crop):
    strip = segment(crop)
    ht = strip.height
    if ht < 9 or set(strip.warnings) - {"edge_rule"}:
        return []
    digits = [m.rect for m in strip.marks if m.height >= ht * 0.52]
    if not 2 <= len(digits) <= 32:
        return []
    return digits


def _slots(gray, key, box):
    """Propose gaps geometrically, then localize again without the disputed ink."""
    x, y, r, b = box
    if (r - x) * (b - y) > 65536 or b - y < 10:
        return
    raw = _cut(gray, box)
    big = _locate(raw)
    if not big:
        return
    height = round(float(np.median([d[3] - d[1] for d in big])))
    if height < 9 or b - y > 2 * height:
        return
    for index in range(len(big) + 1):
        left = big[index - 1][2] if index else 0
        right = big[index][0] if index < len(big) else raw.shape[1]
        if not max(3, 0.17 * height) <= right - left <= 1.05 * height:
            continue
        other = np.hstack((raw[:, :left], raw[:, right:]))
        if not other.size:
            continue
        _, paper, dark = normalize(other)
        if paper - dark < 35:
            continue
        missing = raw.copy()
        missing[:, left:right] = paper
        if _locate(missing) != big:
            continue
        yield Slot(
            key, tuple(box), (x + left, y, x + right, b), index, len(big), height, dark, paper
        )


def _ink(raw, s):
    return np.clip((s.paper - raw.astype(np.float32)) / (s.paper - s.dark), 0, 1)


def _shape(raw, s):
    """Geometry of isolated marks. A large mark, ring or dash cannot train a dot."""
    ink = _ink(raw, s)
    rect = bounds(ink >= 0.47)
    if not rect:
        return None
    x, y, r, b = rect
    h, w = b - y, r - x
    scale = s.height
    if min(w, h) < 2 or max(w, h) > 0.44 * scale or min(w, h) < 0.075 * scale:
        return None
    if w > 1.75 * h or h > 1.75 * w or w > scale * 0.39:
        return None
    if not 0.19 <= (x + r) / (2 * s.width) <= 0.81:
        return None
    core = ink[y:b, x:r]
    if core.mean() < 0.53 or core.max() < 0.69:
        return None
    mid = core[(h - 1) // 2 : h // 2 + 1, (w - 1) // 2 : w // 2 + 1]
    if mid.mean() < 0.60:
        return None
    if cv2.connectedComponents((core >= 0.47).astype(np.uint8))[0] != 2:
        return None
    cy = (y + b) / (2 * ink.shape[0])
    if 0.07 <= cy <= 0.64:
        kind = "·"
    elif 0.71 <= cy <= 0.96 and h < 0.3 * scale and h <= 1.44 * w:
        kind = "."
    else:
        return None
    mark = (x + s.box[0], y + s.box[1], r + s.box[0], b + s.box[1])
    fingerprint = hashlib.sha256(f"{w}x{h}:".encode() + raw[y:b, x:r].tobytes()).digest()
    return Sample(s, mark, kind, fingerprint, ink)


def _context(s):
    # Page geometry only. Width and height come from neighboring strokes.
    return np.array(
        [s.width / s.height, (s.box[3] - s.box[1]) / s.height, np.log(s.height), float(s.edge)]
    )


def _intercept(x, y, height):
    """Theil-Sen trend of one coordinate against the other, centered on this slot."""
    if len(x) < 3:
        return None
    i, j = np.triu_indices(len(x), 1)
    if np.min(np.abs(x[i] - x[j])) < 0.9 * height:
        return None
    slope = np.median((y[i] - y[j]) / (x[i] - x[j]))
    if abs(slope) > 0.04:
        return None
    center = float(np.median(y - slope * x))
    if np.median(np.abs(y - center - slope * x)) > 0.08 * height:
        return None
    return center


def _registered(slot, group, horizontal=None):
    """Use other slots in the row as a baseline, allowing small scanner skew.

    Each group fits a separate line. Positions and heights are estimated
    before any comparison with the withheld mark.
    """
    if len(group) < 3:
        return None
    x0, y0, r, b = slot.box
    h, w = b - y0, r - x0
    x = np.asarray([(d.mark[0] + d.mark[2] - x0 - r) * 0.5 for d in group])
    y = np.asarray([(d.mark[1] + d.mark[3]) * 0.5 - y0 for d in group])
    center = _intercept(x, y, slot.height)
    if center is None or not 0.05 * h <= center <= 0.97 * h:
        return None
    cx = horizontal - x0 if horizontal is not None else w * 0.5
    layers = []
    for d in group:
        src = d.ink
        a, c, u, v = d.mark
        dx = cx - (a + u - 2 * d.slot.box[0]) * 0.5
        dy = center - (c + v - 2 * d.slot.box[1]) * 0.5
        matrix = np.array([[1, 0, dx], [0, 1, dy]], np.float32)
        layers.append(cv2.warpAffine(src, matrix, (w, h), flags=cv2.INTER_LINEAR))
    return np.mean(layers, axis=0), center + y0


class Forecaster:
    """Page-scoped donor lookup, independent of any OCR or submitted values."""

    def __init__(self, gray, boxes, *, register="xy"):
        self.register = register
        self.memo = {}
        self.slots = defaultdict(list)
        self.marks = []
        self.hashes = defaultdict(set)
        for key, region in boxes:
            for s in _slots(gray, key, region):
                self.slots[key].append(s)
                sample = _shape(_cut(gray, s.box), s)
                if sample:
                    self.marks.append(sample)
                    self.hashes[key].add(sample.fingerprint)
        self.marks.sort(key=lambda a: (a.slot.field, a.slot.index))
        self.features = np.asarray([_context(m.slot) for m in self.marks])

        self.xx = np.asarray([(m.mark[0] + m.mark[2]) / 2 for m in self.marks])
        self.yy = np.asarray([(m.mark[1] + m.mark[3]) / 2 for m in self.marks])

    def predict(self, slot):
        if slot not in self.memo:
            self.memo[slot] = self._make_prediction(slot)
        return self.memo[slot]

    def _columns(self, slot, exclude, label):
        if self.register != "xy":
            return None, ()
        x0, y0, r, b = slot.box
        x = (r + x0) * 0.5
        y = (b + y0) * 0.5
        candidates = np.where(
            (np.abs(self.xx - x) < 0.43 * slot.height) & (np.abs(self.yy - y) < 36 * slot.height)
        )[0]
        taken = set(self.hashes[slot.key]) | {a.fingerprint for a in exclude}
        keep = []
        for j in sorted(candidates, key=lambda j: abs(self.yy[j] - y)):
            m = self.marks[j]
            if (
                m.shape != label
                or m.fingerprint in taken
                or not _disjoint(m.slot.field, slot.field)
                or not 0.6 * slot.height < m.slot.height < 1.6 * slot.height
                or any(not _disjoint(m.slot.field, c.slot.field) for c in [*exclude, *keep])
            ):
                continue
            taken.add(m.fingerprint)
            keep.append(m)
            if len(keep) == 16:
                break
        if len(keep) < MINIMUM:
            return None, ()
        keep.sort(key=lambda m: m.mark[1])
        along = np.array([(m.mark[1] + m.mark[3]) * 0.5 - y for m in keep])
        across = np.array([(m.mark[0] + m.mark[2]) * 0.5 for m in keep])
        shifts = tuple(_intercept(along[q::2], across[q::2], slot.height) for q in (0, 1))
        if any(v is None or abs(v - x) > 0.23 * slot.width for v in shifts):
            return None, ()
        if abs(shifts[0] - shifts[1]) > 0.13 * slot.height:
            return None, ()
        return shifts, tuple(keep)

    def _make_prediction(self, slot):
        # Quarantine the complete field. Do not count repeated/copied marks
        # as fresh measurements. A donor and a target cannot share pixels.
        if len(self.marks) < MINIMUM:
            return None
        distance = np.abs(self.features - _context(slot)) @ np.array([2.0, 0.8, 0.7, 0.3])
        same_row = np.abs(self.yy - (slot.box[1] + slot.box[3]) / 2) <= 0.58 * slot.height
        bank = []
        seen = set(self.hashes[slot.key])
        priority = distance
        if self.register:
            close = same_row & (distance <= 1.1)
            priority = distance - 1.5 * close
        near = []
        for j in np.argsort(priority, kind="stable"):
            if distance[j] > 1.1:
                break
            m = self.marks[j]
            if m.fingerprint in seen or not _disjoint(m.slot.field, slot.field):
                continue
            if any(not _disjoint(m.slot.field, t.slot.field) for t in bank):
                continue
            seen.add(m.fingerprint)
            bank.append(m)
            if same_row[j]:
                near.append(m)
            if len(bank) == 16:
                break
        if len(bank) < MINIMUM:
            return None
        high = sum(m.shape == "·" for m in bank)
        if max(high, len(bank) - high) < len(bank) * 0.80:
            return None
        label = "·" if high > len(bank) / 2 else "."
        bank = [m for m in bank if m.shape == label]
        if len(bank) < MINIMUM:
            return None
        # Keep fields disjoint across the two predictions.
        near = sorted((d for d in near if d.shape == label), key=lambda d: d.mark[0])
        if self.register and len(near) >= MINIMUM:
            shifts, columns = self._columns(slot, near, label)
            left, right = (
                _registered(slot, near[start::2], shifts[start] if shifts else None)
                for start in (0, 1)
            )
            if left and right and abs(left[1] - right[1]) <= 0.13 * slot.height:
                return Prediction(
                    slot, near, (left[0], right[0]), (left[1], right[1]), shifts, columns
                )
        # Independent pixel averages in normalized gap coordinates.
        views = np.stack([stretch(m.ink, slot.width, slot.box[3] - slot.box[1]) for m in bank])
        a, b = views[::2].mean(0), views[1::2].mean(0)
        return Prediction(slot, bank, (a, b))


def _parse(text):
    if set(text) - set(DIGITS + SEPARATORS + " "):
        return None
    index = 0
    gaps = defaultdict(str)
    offsets = {0: 0}
    for j, c in enumerate(text):
        if c in DIGITS:
            index += 1
            offsets[index] = j + 1
        elif c != " ":
            gaps[index] += c
    return index, gaps, offsets


def _candidate(p, old):
    """Fixed physical alternatives. Do not squeeze a dash into a dot's footprint."""
    plane = np.zeros_like(p.model)
    if not old:
        return plane
    h, w = plane.shape
    diameter = p.slot.height
    if old in ("-", "−"):
        dx = max(2, round(0.45 * diameter))
        dy = max(1, round(0.104 * diameter))
        center = 0.54
    elif old == ".":
        dx = dy = max(2, round(0.17 * diameter))
        center = 0.83
    else:
        return None
    dx = min(w, dx)
    top = max(0, min(h - dy, round(center * h - 0.5 * dy)))
    left = (w - dx) // 2
    plane[top : top + dy, left : left + dx] = stretch(typeset(old, "Tinos"), dx, dy)
    return plane


def _relative(actual, base, alt):
    return float(
        ((actual - base) ** 2 - (actual - alt) ** 2).sum()
        / max(float(((base - alt) ** 2).sum()), 0.01)
    )


def _pair(p, gray, text, old, alternative, page, detail, *, observed=None):
    s = p.slot
    raw = _cut(gray, s.box)
    actual = _ink(raw, s)
    base = _candidate(p, old)
    if base is None:
        return None
    alt = p.model
    margin = min(_relative(actual, base, view) for view in p.halves)
    match = float(2 * (actual * alt).sum() / max(float((actual**2 + alt**2).sum()), 0.01))
    # A completely withheld cell has a predicted aperture. Once the cell
    # is opened, use the measured gap to veto digit intrusions. No refitting.
    test = s if observed is None else observed
    sample = _shape(_cut(gray, test.box), test)
    if sample is None or sample.shape != p.donors[0].shape:
        return None
    if not s.box[0] <= sample.mark[0] < sample.mark[2] <= s.box[2]:
        return None
    if any(m.fingerprint == sample.fingerprint for m in (*p.donors, *p.columns)):
        return None
    # This stage can veto a poor match. It cannot adjust the template, labels
    # or coordinates. No digit shape is evidence for the point.
    if margin <= 0 or match < 0.55:
        return None
    x, y, r, b = s.field
    region = _cut(gray, s.field)
    sl = slice(None), slice(s.box[0] - x, s.box[2] - x)
    left = np.full_like(region, s.paper)
    right = left.copy()
    left[sl] = gray_ink(base, s.paper, s.dark)
    right[sl] = gray_ink(alt, s.paper, s.dark)
    refs = [
        {"id": d.slot.key, "page": page, "mark": d.slot.index, "box": list(d.mark)}
        for d in p.donors
    ]
    meta = {
        "face": "Page exemplars",
        "fit": "held-out gap" if observed is None else "withheld cell",
        "line_y": list(p.line_y) if p.line_y else None,
        "line_x": list(p.line_x) if p.line_x else None,
        "column_donors": [
            {"id": d.slot.key, "page": page, "mark": d.slot.index, "box": list(d.mark)}
            for d in p.columns
        ],
        "paper": s.paper,
        "dark": s.dark,
        "scope": list(s.box),
        "observed_box": list(sample.mark),
        "fold": "leave-field-out",
        "a": [
            {
                "glyph": old,
                "method": "blank" if not old else "Tinos",
                "box": list(s.box),
                "slot": s.index,
            }
        ],
        "b": [
            {
                "glyph": sample.shape,
                "method": "split donor average",
                "donors": refs,
                "box": list(s.box),
                "slot": s.index,
            }
        ],
    }
    result = compare(
        region, s.field, Pair(text, alternative, left, right, meta), s.paper, detail=detail
    )
    if not result["stable"] or result["preference"] != 1 or result["flip_pixels"] < 2:
        return None
    return dict(
        comparison=result,
        slot=s,
        donors=refs,
        left=left,
        right=right,
        match=match,
        margin=margin,
        strength=round(min(0.998, 0.48 * match + 0.52 * min(1, margin)), 6),
    )


def challenge(page, gray, key, text, forecaster, *, detail=True, withheld=None):
    """A single contradicted gap warrants review. No claim of full-string identity."""
    parsed = _parse(text)
    if not parsed:
        return None
    count, gaps, positions = parsed
    outcomes = []
    for slot in forecaster.slots.get(key, ()):
        if count != slot.length:
            continue
        old = gaps[slot.index]
        j = positions[slot.index]
        if text[j : j + len(old)] != old:
            continue
        candidates = []
        if withheld is not None and (withheld.slot.index, withheld.slot.length) == (
            slot.index,
            count,
        ):
            candidates.append(withheld)
        candidates.append(forecaster.predict(slot))
        for point in candidates:
            if point is None:
                continue
            label = point.donors[0].shape
            if old == label:
                continue
            alternative = text[:j] + label + text[j + len(old) :]
            item = _pair(
                point,
                gray,
                text,
                old,
                alternative,
                page,
                detail,
                observed=slot if point is withheld else None,
            )
            if item:
                outcomes.append(item)
                break
    return outcomes[0] if len(outcomes) == 1 else None
