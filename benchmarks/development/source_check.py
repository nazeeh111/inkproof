"""Do source-sized renderings support the changes suggested by the classifier?"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from replay import pages, resolve, scores

from inkproof.atlas import _centroid, fit
from inkproof.comparison import Pair, compare, gray_ink
from inkproof.numeric import raster, reading
from inkproof.raster import stretch


def advise(fields):
    fit(fields)
    slots = [
        (fi, k, m)
        for fi, f in enumerate(fields)
        for k, m in enumerate(f.strip.marks)
        if k in f.readings
    ]
    patches = np.stack([m.sample for _, _, m in slots])
    aspect = np.array([m.aspect for _, _, m in slots])
    height = np.array([m.height for _, _, m in slots])
    old = np.stack([fields[i].readings[k].costs for i, k, m in slots])
    # Eligibility and trimming must use single-mark scores. Using the fitted
    # page costs here can indirectly leak the target through a donor's fold.
    bank = np.stack([fields[i].readings[k].generic for i, k, m in slots])
    aux = scores(patches, aspect)
    reranked, changed = resolve(old, patches, aspect, height)
    initial = old.argmin(1)
    final = reranked.argmin(1)
    aux_label = aux.argmin(1)
    eligible = np.array([not m.fragile and m.height >= 8 for i, k, m in slots])
    eligible &= np.partition(aux, 1, axis=1)[:, 1] >= 40
    eligible &= bank[np.arange(len(slots)), aux_label] < 0.18
    folds = np.array([fields[i].fold for i, _, _ in slots])
    prototype = {}
    for fold in range(4):
        for digit in range(10):
            ids = np.where(eligible & (folds != fold) & (aux_label == digit))[0]
            if len(ids) < 3:
                continue
            avg, keep = _centroid(patches, bank.min(1), ids)
            assert not (folds[keep] == fold).any()
            prototype[(fold, digit)] = avg
    return slots, initial, final, prototype, np.where(changed)[0]


def compare_reorders(fields, gray):
    slots, before, after, prototype, changed = advise(fields)
    results = []
    for idx in changed:
        fi, k, m = slots[idx]
        f = fields[fi]
        left, top, right, bottom = f.box
        scan = gray[top:bottom, left:right]
        base = reading(f)
        first = raster(f, base, base)[0]
        x, y, r, b = m.rect
        pairs = {}
        a, beta = int(before[idx]), int(after[idx])
        for name, weight in [("atlas", 0.0), ("mixture", 0.70), ("source", 1.0)]:
            use_source = weight > 0
            if use_source and not all((f.fold, d) in prototype for d in (a, beta)):
                continue
            rendered = []
            for digit in (a, beta):
                model = f.readings[k].templates[digit]
                if use_source:
                    model = (1 - weight) * model + weight * prototype[(f.fold, digit)]
                out = first.copy()
                out[y:b, x:r] = gray_ink(stretch(model, r - x, b - y), f.strip.paper, f.strip.dark)
                rendered.append(out)
            if name == "atlas":
                assert np.array_equal(rendered[0], first)
            cmp = compare(
                scan, f.box, Pair(str(a), str(beta), *rendered, {}), f.strip.paper, detail=False
            )
            favored = cmp["preference"] > 0
            robust = favored and cmp["stable"] and cmp["flip_pixels"] >= 2
            pairs[name] = (favored, robust)
        results.append((fi, k, base, beta, pairs))
    return results


def main():
    cv2.setNumThreads(1)
    results = defaultdict(Counter)
    for pg, pixels, fields in pages([Path(p) for p in sys.argv[1:]]):
        predictions = compare_reorders(fields, pixels)
        for i, k, original, new, pairs in predictions:
            truth = pg["words"][i]["text"]
            aligned = len(truth) == len(original) and all(
                a.isdigit() == b.isdigit() for a, b in zip(truth, original, strict=True)
            )
            keys = ["all"]
            if aligned:
                keys += ["alignable", "corrected" if str(new) == truth[k] else "still_wrong"]
            for key in keys:
                result = results[key]
                result["n"] += 1
                for name, (favored, robust) in pairs.items():
                    result[name + "_available"] += 1
                    result[name + "_preferred"] += favored
                    result[name + "_stable"] += robust
        print(pg["id"], len(predictions), file=sys.stderr, flush=True)
    print(json.dumps(dict(results), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
