"""Cross-fitted numerical typography from unlabeled ink.

The first stage knows only a finite alphabet, source rectangles and page
identity. It can propose characters even when all submitted text is wrong.
The second stage fits a small bank on *other*, disjoint rectangles. Both
stages expose their disagreement instead of trusting fitted glyphs blindly.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import numpy as np

from .raster import FACES, bounds, stretch, typeset
from .segments import PH, PW, Strip

DIGITS = "0123456789"
NVAR = 9


def _unfooted(glyph):
    """Some grotesques set a one without a horizontal foot."""
    high = glyph.copy()
    row = round(0.7 * high.shape[0])
    high[row:] = high[row - 1]
    x_left, t, r, b = bounds(high > 0.45)
    return high[t:b, x_left:r]


@dataclass
class Field:
    """Input for correspondence estimation. Deliberately has no text slot."""

    page: int
    key: str
    box: tuple[int, int, int, int]
    strip: Strip
    fold: int = 0
    readings: dict = field(default_factory=dict)
    face: str = FACES[0]
    identity: int | None = None


@dataclass
class Reading:
    costs: np.ndarray
    generic: np.ndarray
    templates: np.ndarray
    sources: list[str]
    voters: np.ndarray
    references: dict
    anchor: int
    clean: bool

    @property
    def digit(self):
        return int(np.argmin(self.costs))

    @property
    def margin(self):
        costs = np.partition(self.costs, 1)
        return float(costs[1] - costs[0])


@lru_cache(maxsize=1)
def _basis():
    patterns = []
    ratio = []
    for face in FACES:
        for c in DIGITS:
            glyph = typeset(c, face)
            kernel = np.ones((3, 3), np.uint8)
            for pattern, filters in [
                (glyph, [(0, 0.46), (0, 1.30), (0.38, 0.75), (-0.38, 0.75), (0.65, 1.55)]),
                (_unfooted(glyph), [(0, 0.45), (0, 1.20), (0.45, 1.0), (-0.4, 0.8)])
                if c == "1"
                else (glyph, [(0, 2.05), (0.76, 2.15), (-0.45, 1.55), (0.9, 0.60)]),
            ]:
                unit = stretch(pattern, PW, PH)
                fat = cv2.dilate(unit, kernel)
                thin = cv2.erode(unit, kernel)
                for alpha, blur in filters:
                    ratio.append(pattern.shape[1] / pattern.shape[0])
                    image = unit * (1 - abs(alpha)) + abs(alpha) * (fat if alpha > 0 else thin)
                    patterns.append(cv2.GaussianBlur(image, (9, 9), blur))
    return np.stack(patterns), np.array(ratio, np.float32).reshape(len(FACES), 10, NVAR)


def _distance(x, y):
    """Photometric residual relative to joint ink energy, batched."""
    a = x.reshape(len(x), -1)
    b = y.reshape(len(y), -1)
    intensity = (a * a).sum(1)[:, None] + (b * b).sum(1)[None, :]
    return np.maximum(0, 1 - (2 * (a @ b.T)) / np.maximum(intensity, 1e-5))


def _set_folds(fields):
    """Union overlapping rectangles, then hold entire components out together."""
    parents = list(range(len(fields)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    active = []

    def identity(f):
        return f.page if f.identity is None else f.identity

    order = sorted(range(len(fields)), key=lambda i: (identity(fields[i]), fields[i].box))
    for i in order:
        item = fields[i]
        x, y, r, b = item.box
        active = [
            j for j in active if identity(fields[j]) == identity(item) and fields[j].box[2] > x
        ]
        for j in active:
            if fields[j].box[1] < b and fields[j].box[3] > y:
                parents[root(i)] = root(j)
        active.append(i)
    # Hash the actual marks, never a mutable ID, claim or the blank margin.
    # Keep overlapping crops in the same fold, independent of input order.
    hashes = {}
    for i, f in enumerate(fields):
        value = hashlib.sha256(b"".join(m.fingerprint for m in f.strip.marks)).digest()
        component = root(i)
        hashes[component] = min(value, hashes.get(component, value))
    for i, f in enumerate(fields):
        f.fold = hashes[root(i)][0] % 4


def _independent_marks(atom, fields, folds, fold):
    """Limit copies to one vote. No exact target patch may serve as a donor."""
    seen = {m.fingerprint for j, (_, _, m) in enumerate(atom) if folds[j] == fold}
    allowed = np.zeros(len(atom), bool)
    # The first authorized copy is chosen by source order, without reading
    # a label. Repetitions within the same source word are also collapsed.
    for j in sorted(
        range(len(atom)),
        key=lambda a: (fields[atom[a][0]].page, fields[atom[a][0]].box, atom[a][1]),
    ):
        if folds[j] == fold:
            continue
        mark = atom[j][2]
        if mark.fingerprint in seen:
            continue
        seen.add(mark.fingerprint)
        allowed[j] = True
    return allowed


def _donor_weight(excess):
    """Continuous influence with a monotone resulting cost for every donor.

    For positive excess d, d*w(d) has derivative
    0.15 + 0.55/(1 + d/0.06)^2. A worse donor can never earn a discount.
    """
    return 0.15 + 0.55 / (1.0 + max(0.0, float(excess)) / 0.06)


def _centroid(samples, costs, indices):
    """Reject shape outliers, cap influence, return a trimmed prototype."""
    idx = np.array(indices, dtype=np.int64)
    median = np.median(samples[idx], axis=0)
    d = _distance(samples[idx], median[None, :, :])[:, 0]
    keep = idx[
        np.argsort(d + 0.15 * costs[idx], kind="stable")[: max(3, min(12, round(len(idx) * 0.8)))]
    ]
    return np.mean(samples[keep], axis=0), keep


def fit(fields: list[Field], *, adapt: bool = True) -> None:
    """Learn templates on three folds and score the fourth. No claim input."""
    atom = []
    for fi, f in enumerate(fields):
        for k, mark in enumerate(f.strip.marks):
            if mark.kind == "digit":
                atom.append((fi, k, mark))
    if not atom:
        return
    _set_folds(fields)
    bank, ratios = _basis()
    samples = np.stack([m.sample for _, _, m in atom])
    aspects = np.array([m.aspect for _, _, m in atom], np.float32)
    folds = np.array([fields[i].fold for i, _, _ in atom])
    reliable = np.array(
        [
            not m.fragile and m.height >= 10 and not set(fields[i].strip.warnings) - {"edge_rule"}
            for i, k, m in atom
        ]
    )
    # Bounded-memory matrix batches. The shape fit is the same for every digit.
    face_cost = []
    selected = []
    for a in range(0, len(atom), 512):
        x = samples[a : a + 512]
        all_scores = _distance(x, bank).reshape(len(x), len(FACES), 10, -1)
        shape_prior = 0.060 * np.minimum(
            1.6, np.log(aspects[a : a + 512, None, None, None] / ratios) ** 2
        )
        all_scores += shape_prior
        face_cost.append(all_scores.min(3))
        selected.append(all_scores.argmin(3))
    scores = np.concatenate(face_cost)
    variants = np.concatenate(selected)
    generic = scores.min(1)
    labels = generic.argmin(1)
    per_face = scores.argmin(2)
    votes = (per_face == labels[:, None]).sum(1)
    best = generic.min(1)
    clear = (
        (np.partition(generic, 1)[:, 1] - best > 0.025) & (best < 0.15) & (votes >= 4) & reliable
    )
    base_face = scores.min(2)
    for fold in range(4):
        ix = np.where(folds == fold)[0]
        if not ix.size:
            continue
        train = _independent_marks(atom, fields, folds, fold)
        style = np.zeros(len(FACES), np.float32)
        if adapt and (train & reliable).sum() >= 6:
            style = np.median(base_face[train & reliable], axis=0)
            style = style - style.min()
        face = FACES[int(style.argmin())]
        allowed = 0.62 * np.minimum(style, 0.08)
        candidate = scores[ix] + allowed[None, :, None]
        costs = candidate.min(1)
        face_choices = candidate.argmin(1)
        bidx = (10 * face_choices + np.arange(10)) * NVAR + variants[
            ix[:, None], face_choices, np.arange(10)
        ]
        refs = {}
        prototypes = {}
        for digit in range(10):
            donors = np.where(train & clear & (labels == digit))[0]
            if not adapt or len(donors) < 3:
                continue
            avg, kept = _centroid(samples, best, donors)
            proto_cost = _distance(samples[ix], avg[None, :, :])[:, 0]
            asp = np.median(aspects[kept])
            proto_cost += 0.060 * np.minimum(1.6, np.log(aspects[ix] / asp) ** 2)
            refs[digit] = [
                {
                    "page": fields[atom[j][0]].page,
                    "id": fields[atom[j][0]].key,
                    "mark": atom[j][1],
                    "box": _mark_box(fields[atom[j][0]], atom[j][2].rect),
                }
                for j in kept
            ]
            prototypes[digit] = (avg, proto_cost)
        # One common influence function, with no OCR labels or target patches.
        for row, index in enumerate(ix):
            i, k, mark = atom[index]
            f = fields[i]
            f.face = face
            sources = [FACES[j] for j in face_choices[row]]
            render = bank[bidx[row]].copy()
            for d, (template, dcost) in prototypes.items():
                blend = _donor_weight(dcost[row] - costs[row, d])
                costs[row, d] = (1 - blend) * costs[row, d] + blend * dcost[row]
                render[d] = (1 - blend) * render[d] + blend * template
                sources[d] = f"{sources[d]}+{blend:.2f} donor"
            f.readings[k] = Reading(
                costs[row].copy(),
                generic[index],
                render,
                sources,
                per_face[index],
                refs,
                int(labels[index]),
                bool(clear[index]),
            )


def _mark_box(f, box):
    return [int(f.box[q % 2] + v) for q, v in enumerate(box)]
