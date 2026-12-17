"""Independent mark comparison after a bounded discriminant reverses the atlas.

Call with exactly the same page-local field group passed to atlas.fit.
Do not change the atlas in place. The comparison is diagnostic only.
"""

from __future__ import annotations

import numpy as np

from inkproof.atlas import _centroid, _mark_box
from inkproof.comparison import Pair, compare, gray_ink
from inkproof.numeric import raster, reading
from inkproof.raster import stretch

try:
    from inkproof.scan_projection import resolve, scores
except ImportError:
    from scan_projection import resolve, scores


def _shortlist(fields):
    slots = [
        (i, k, mark)
        for i, f in enumerate(fields)
        for k, mark in enumerate(f.strip.marks)
        if k in f.readings
    ]
    if not slots:
        return slots, {}, []
    costs = np.stack([fields[i].readings[k].costs for i, k, _ in slots])
    samples = np.stack([m.sample for _, _, m in slots])
    height = np.array([m.height for _, _, m in slots])
    aspect = np.array([m.aspect for _, _, m in slots])
    revised, changed = resolve(costs, samples, aspect, height)
    if not changed.any():
        return slots, {}, []
    # Use only local scores for the off-target donor filter and trimming.
    # A second pass over page-adapted scores could reuse the disputed mark.
    generic = np.stack([fields[i].readings[k].generic for i, k, _ in slots])
    fold = np.array([fields[i].fold for i, _, _ in slots])
    aux = scores(samples, aspect)
    label = aux.argmin(1)
    good = np.array([not m.fragile and m.height >= 8 for _, _, m in slots])
    good &= np.partition(aux, 1, axis=1)[:, 1] >= 40
    good &= generic[np.arange(len(slots)), label] < 0.18
    disputed = [
        (int(j), int(costs[j].argmin()), int(revised[j].argmin())) for j in np.flatnonzero(changed)
    ]
    requested = sorted({(fold[j], d) for j, a, b in disputed for d in (a, b)})
    bank = {}
    for held, digit in requested:
        chosen = np.flatnonzero(good & (fold != held) & (label == digit))
        if len(chosen) < 3:
            continue
        avg, indices = _centroid(samples, generic.min(1), chosen)
        refs = []
        for idx in indices:
            field_id, slot, mark = slots[idx]
            other = fields[field_id]
            refs.append(
                {
                    "page": other.page,
                    "id": other.key,
                    "mark": slot,
                    "box": _mark_box(other, mark.rect),
                }
            )
        bank[(held, digit)] = (avg, refs)
    return slots, bank, disputed


def _render(field, index, common, model):
    x, y, r, b = field.strip.marks[index].rect
    layer = common.copy()
    layer[y:b, x:r] = gray_ink(stretch(model, r - x, b - y), field.strip.paper, field.strip.dark)
    return layer


def source_pairs(fields, gray: np.ndarray, *, detail: bool = True):
    """Check disputed labels on disjoint source examples. Never overwrite a claim.

    Unavailable or conflicting pairs need review. A stable result applies to
    the recorded shapes only. The auxiliary labeler is shared across donors.
    """
    if len({f.page for f in fields}) > 1:
        raise ValueError("Pass one fitted page at a time")
    slots, bank, disputed = _shortlist(fields)
    out = []
    for j, old, new in disputed:
        i, k, mark = slots[j]
        f = fields[i]
        base = reading(f)
        alternative = base[:k] + str(new) + base[k + 1 :]
        event = {
            "page": f.page,
            "id": f.key,
            "mark": k,
            "box": _mark_box(f, mark.rect),
            "atlas": base,
            "alternative": alternative,
            "state": "missing_donors",
        }
        out.append(event)
        if not all((f.fold, d) in bank for d in (old, new)):
            continue
        a, refs_a = bank[(f.fold, old)]
        b, refs_b = bank[(f.fold, new)]
        x, y, r, h = f.box
        # Refuse to use a direct or indirect overlap through the same fold.
        for ref in refs_a + refs_b:
            left, top, right, bottom = ref["box"]
            if left < r and top < h and right > x and bottom > y:
                raise ValueError("A source exemplar overlaps its target")
        common = raster(f, base, base)[0]
        hypotheses = Pair(
            base,
            alternative,
            _render(f, k, common, a),
            _render(f, k, common, b),
            {
                "fit": "disjoint source prototypes",
                "fold": f.fold,
                "paper": f.strip.paper,
                "dark": f.strip.dark,
                "a": [{"slot": k, "glyph": str(old), "donors": refs_a}],
                "b": [{"slot": k, "glyph": str(new), "donors": refs_b}],
            },
        )
        comparison = compare(gray[y:h, x:r], f.box, hypotheses, f.strip.paper, detail=detail)
        event["comparison"] = comparison
        preference = comparison["preference"]
        if not comparison["stable"] or comparison.get("flip_pixels", 0) < 2:
            event["state"] = "unstable"
        else:
            event["state"] = "alternative" if preference > 0 else "atlas"
    return out
