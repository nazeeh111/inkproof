"""Optional cross-fitted ink prototypes for underrepresented digit shapes.

Run once after atlas.fit on the identical complete group of fields. A donor
can propose only its strict, unadapted font-bank winner. Fitted readings do
not become new labels. No digit needs to be represented.
"""

from __future__ import annotations

import numpy as np

from . import atlas


def _residual(samples, aspects, proto, kept, target):
    """Use the same photometric distance and aspect prior as the atlas."""
    cost = atlas._distance(samples[target], proto[None])[:, 0]
    aspect = np.median(aspects[kept])
    cost += 0.060 * np.minimum(1.6, np.log(aspects[target] / aspect) ** 2)
    return cost


def _replicated(samples, aspects, best, folds, pool):
    """Each training fold must improve on the external bank in held-out ink."""
    if len(pool) < 4 or len(np.unique(folds[pool])) < 2:
        return None
    for fold in np.unique(folds[pool]):
        train = pool[folds[pool] != fold]
        check = pool[folds[pool] == fold]
        proto, kept = atlas._centroid(samples, best, train)
        costs = _residual(samples, aspects, proto, kept, check)
        if np.median(best[check] - costs) <= 0:
            return None
    proto, kept = atlas._centroid(samples, best, pool)
    return (proto, kept) if len(np.unique(folds[kept])) >= 2 else None


def supplement(fields: list[atlas.Field]) -> None:
    """Add only missing digit prototypes. Call only in the adaptive arm."""
    atom = [
        (i, k, m)
        for i, f in enumerate(fields)
        for k, m in enumerate(f.strip.marks)
        if m.kind == "digit"
    ]
    if len(atom) < 5:
        return
    folds = np.array([fields[i].fold for i, _, _ in atom])
    samples = np.stack([m.sample for _, _, m in atom])
    aspects = np.array([m.aspect for _, _, m in atom], np.float32)
    generic = np.stack([fields[i].readings[k].generic for i, k, _ in atom])
    labels = generic.argmin(1)
    best = generic.min(1)
    # Exclude ties and marks past the fixed bank's useful quality range.
    usable = (best < 0.23) & (np.partition(generic, 1)[:, 1] > best)
    usable &= np.array(
        [
            not m.fragile
            and not m.faint
            and m.height >= 10
            and not set(fields[i].strip.warnings) - {"edge_rule"}
            for i, _, m in atom
        ]
    )
    for fold in range(4):
        target = np.flatnonzero(folds == fold)
        if not target.size:
            continue
        i, k, _ = atom[target[0]]
        existing = fields[i].readings[k].references
        # With a sparse alphabet, repeated variants of a single symbol
        # can masquerade as several digits. Require strong independent
        # prototypes for a majority of the alphabet before supplementing.
        if len(existing) <= len(atlas.DIGITS) // 2 or len(existing) == len(atlas.DIGITS):
            continue
        train = atlas._independent_marks(atom, fields, folds, fold) & usable
        for digit in range(10):
            if digit in existing:
                continue
            pool = np.flatnonzero(train & (labels == digit))
            if len({atom[j][0] for j in pool}) < 3:
                continue
            fit = _replicated(samples, aspects, best, folds, pool)
            if fit is None:
                continue
            proto, kept = fit
            costs = _residual(samples, aspects, proto, kept, target)
            refs = [
                {
                    "page": fields[atom[j][0]].page,
                    "id": fields[atom[j][0]].key,
                    "mark": atom[j][1],
                    "box": atlas._mark_box(fields[atom[j][0]], atom[j][2].rect),
                }
                for j in kept
            ]
            for j, cost in zip(target, costs, strict=True):
                i, k, _ = atom[j]
                rd = fields[i].readings[k]
                blend = atlas._donor_weight(cost - rd.costs[digit])
                rd.costs[digit] = (1 - blend) * rd.costs[digit] + blend * cost
                rd.templates[digit] = (1 - blend) * rd.templates[digit] + blend * proto
                rd.sources[digit] += f"+{blend:.2f} replicated donor"
                rd.references = {**rd.references, digit: refs}
