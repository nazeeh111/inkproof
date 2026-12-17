"""Re-run development comparisons and independently replay every disputed patch."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import cv2

from inkproof.witness import replay

try:
    from inkproof.donor_check import source_pairs

    from inkproof.segments import plus_shape
except ImportError:
    from donor_check import source_pairs
    from plus_shape import plus_shape

from replay import measure, pages, proposals


def check(rec, gray, fields):
    predicted, _ = proposals(fields)
    stats, _ = measure(rec, predicted)
    events = source_pairs(fields, gray)
    index = {f.key: i for i, f in enumerate(fields)}
    detail = Counter()
    for event in events:
        if event["state"] != "missing_donors":
            metrics = replay(event["comparison"]["witness"], gray)
            assert metrics["gap"] == event["comparison"]["probes"]["nominal"]
            detail["replayed"] += 1
        truth = rec["words"][index[event["id"]]]["text"]
        initial = event["atlas"]
        k = event["mark"]
        aligned = len(initial) == len(truth) and all(
            a.isdigit() == b.isdigit() for a, b in zip(initial, truth, strict=True)
        )
        detail[event["state"]] += 1
        if aligned:
            if event["alternative"][k] == truth[k]:
                detail[f"{event['state']}_corrected"] += 1
            else:
                detail[f"{event['state']}_still_wrong"] += 1
    return stats, detail


def main():
    cv2.setNumThreads(1)
    results = {}
    by_variant = {"original": {}, "sign": {}}
    for rec, gray, fields in pages([Path(p) for p in sys.argv[1:]]):
        for variant in ("original", "sign"):
            if variant == "sign":
                for f in fields:
                    f.readings.clear()
                    for mark in f.strip.marks:
                        if mark.kind in ("digit", "+"):
                            x, y, r, b = mark.rect
                            mark.kind = (
                                "+"
                                if plus_shape(f.strip.ink[y:b, x:r], f.strip.height)
                                else "digit"
                            )
            stats, detail = check(rec, gray, fields)
            results.setdefault(variant, Counter()).update(detail)
            by_variant[variant][rec["id"]] = stats
        print(rec["id"], file=sys.stderr, flush=True)
    print(json.dumps(dict(events=results, stats=by_variant), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
