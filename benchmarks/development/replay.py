"""Compare shape proposals on approved development pages only.

Load the same non-text boxes, segment, fit InkProof's original atlas, and
run class tie-breaking. Only the final measurement block uses labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkproof.atlas import Field, fit
from inkproof.segments import segment

try:
    from inkproof.scan_projection import resolve, scores
except ImportError:
    from scan_projection import resolve, scores


def pages(paths):
    for path in paths:
        for line in path.read_text().splitlines():
            page = json.loads(line)
            if page.get("split") != "dev":
                raise ValueError("Development pages only")
            image = (path.parent / page["image"]).resolve()
            if not image.is_relative_to(path.parent.resolve()):
                raise ValueError("Manifest image must be inside the corpus")
            if hashlib.sha256(image.read_bytes()).hexdigest() != page["sha256"]:
                raise ValueError("Image changed")
            pixels = np.asarray(Image.open(image).convert("L"))
            fields = []
            for w in page["words"]:
                x, y, x1, y1 = w["box"]
                fields.append(Field(0, w["id"], (x, y, x1, y1), segment(pixels[y:y1, x:x1])))
            yield page, pixels, fields


def proposals(fields):
    fit(fields)
    digit_marks = [
        (r, i, m)
        for r, f in enumerate(fields)
        for i, m in enumerate(f.strip.marks)
        if m.kind == "digit"
    ]
    patches = np.stack([m.sample for _, _, m in digit_marks])
    aspect = np.array([m.aspect for _, _, m in digit_marks])
    heights = np.array([m.height for _, _, m in digit_marks])
    old = np.stack([fields[r].readings[i].costs for r, i, _ in digit_marks])
    tic = time.process_time()
    new, roll = resolve(old, patches, aspect, heights)
    elapsed = time.process_time() - tic
    raw = scores(patches, aspect)
    assert np.all(new >= old)
    assert np.array_equal(old[~roll], new[~roll])
    for_change = {
        (r, i): (str(a.argmin()), str(b.argmin()), str(c.argmin()))
        for (r, i, _), a, b, c in zip(digit_marks, old, new, raw, strict=True)
    }
    return [
        [for_change.get((r, i), (mark.kind,) * 3) for i, mark in enumerate(f.strip.marks)]
        for r, f in enumerate(fields)
    ], elapsed


def measure(page, predictions):
    result = Counter()
    changes = Counter()
    for w, proposed in zip(page["words"], predictions, strict=True):
        truth = w["text"]
        old, new, raw = ("".join(t[j] for t in proposed) for j in range(3))
        result["fields"] += 1
        result["atlas_wrong"] += old != truth
        result["rerank_wrong"] += new != truth
        result["uncapped_wrong"] += raw != truth
        result["regressed"] += old == truth and new != truth
        result["improved"] += old != truth and new == truth
        result["reordered_marks"] += sum(a != b for a, b in zip(old, new, strict=True))
        result["fields_reordered"] += old != new
        aligned = len(old) == len(truth) and all(
            a.isdigit() == b.isdigit() for a, b in zip(old, truth, strict=True)
        )
        if not aligned:
            continue
        result["aligned_fields"] += 1
        for t, a, b, u in zip(truth, old, new, raw, strict=True):
            if t not in "0123456789":
                continue
            result["digits"] += 1
            result["atlas_digit_wrong"] += a != t
            result["rerank_digit_wrong"] += b != t
            result["uncapped_digit_wrong"] += u != t
            result["digit_regressed"] += a == t and b != t
            result["digit_improved"] += a != t and b == t
            result["both_wrong_same"] += a == u and a != t
            result["digit_reordered"] += a != b
            if a != b:
                changes[f"{t} {a} {b}"] += 1
    return result, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path, nargs="+")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    by_page = {}
    aggregate = defaultdict(Counter)
    changes = Counter()
    time_used = 0.0
    for rec, _, fields in pages(args.pages):
        pred, elapsed = proposals(fields)
        stats, delta = measure(rec, pred)
        time_used += elapsed
        by_page[rec["id"]] = stats
        aggregate[rec.get("condition", "published")].update(stats)
        aggregate["all"].update(stats)
        changes.update(delta)
    print(
        json.dumps(
            {
                "by_page": by_page,
                "summary": dict(aggregate),
                "digit_changes_truth_old_new": changes,
            },
            sort_keys=True,
            indent=2,
        )
    )

    print(f"Reranking CPU seconds {time_used:.4f}", file=sys.stderr)


if __name__ == "__main__":
    main()
