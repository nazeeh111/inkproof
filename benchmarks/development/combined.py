"""Check how the sign rule and mark adviser combine on development pages."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2

try:
    from inkproof.segments import plus_shape
except ImportError:
    from plus_shape import plus_shape
from replay import measure, pages, proposals

cv2.setNumThreads(1)
by_page = {}
all_stats = defaultdict(Counter)
all_changes = Counter()
old_stats = Counter()
new_stats = Counter()
for record, _, fields in pages([Path(p) for p in sys.argv[1:]]):
    types = []
    for f in fields:
        before_after = []
        for mark in f.strip.marks:
            if mark.kind not in ("digit", "+"):
                before_after.append(None)
                continue
            x, y, r, b = mark.rect
            prior = mark.kind
            patch = f.strip.ink[y:b, x:r]
            mark.kind = "+" if plus_shape(patch, f.strip.height) else "digit"
            before_after.append((prior, mark.kind))
        types.append(before_after)
    proposed, _ = proposals(fields)
    stats, changes = measure(record, proposed)
    for signs, word in zip(types, record["words"], strict=True):
        if len(signs) != len(word["text"]):
            continue
        for truth, pair in zip(word["text"], signs, strict=True):
            if pair is None:
                continue
            for counter, guess in zip((old_stats, new_stats), pair, strict=True):
                counter["n"] += 1
                if truth == "+":
                    counter["truth_plus"] += 1
                    counter["correct" if guess == "+" else "missed"] += 1
                elif guess == "+":
                    counter["false"] += 1
    by_page[record["id"]] = stats
    all_stats[record.get("condition", "published")].update(stats)
    all_stats["all"].update(stats)
    all_changes.update(changes)
    print(record["id"], stats["atlas_wrong"], stats["rerank_wrong"], file=sys.stderr, flush=True)
print(
    json.dumps(
        dict(
            by_page=by_page,
            summary=all_stats,
            changes=all_changes,
            old_sign=old_stats,
            new_sign=new_stats,
        ),
        indent=2,
        sort_keys=True,
    )
)
