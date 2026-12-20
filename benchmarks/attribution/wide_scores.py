"""Paired exploratory comparison over the same 600 labels.

Widen each aperture horizontally by floor(height/2) at both ends. Report
right, wrong, and withheld tallies as well as transitions in each direction.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .evaluate import ALL, RESULT, bind, lines, publish, require, sha, text_position
from .widen import check_context

WIDE = RESULT / "wider"
PIN = "5aa198471539efd8aba141fcdc67c30317012da833d9cb51b89b50180e486869"


def combine(geometry=None):
    contexts = RESULT / "context"
    check_context(contexts)
    seal = WIDE / "PREDICTIONS.sha256"
    require(sha(seal) == PIN, "Different context prediction seal")
    for line in seal.read_text().splitlines():
        pin, name = line.split("  ")
        require(sha(WIDE / name) == pin, "Different " + name)
    gt = bind()
    new = []
    predictions = lines(WIDE / "geometry.jsonl")
    if geometry:
        require(lines(geometry) == predictions, "Wider geometry changed")
    for row, coord, g, c in zip(
        gt,
        lines(contexts / "coordinates.jsonl"),
        predictions,
        lines(WIDE / "ctc.jsonl"),
        strict=True,
    ):
        require(row["id"] == coord["id"] == g["id"] == c["id"], "Shifted input")
        require(c["image_sha256"] == coord["sha256"] == g["image_sha256"], "Different wider image")
        require(row["n"] == g["n_digits"] == c["n_digits"], "Changed count")
        alt = dict(
            **g["pred"],
            greedy=text_position(c["greedy"]["text"], row["n"]),
            conditional=None if c["slot"] is None else (c["slot"] or -1),
        )
        require(set(alt) == set(ALL), "Incomplete decisions")
        new.append(
            dict(
                id=row["id"],
                label=row["label"],
                target=row["target"],
                scan=row["scan"],
                original=row["pred"],
                extended=alt,
                greedy=row["greedy"],
                new_text=c["greedy"]["text"],
                flags=row["flags"],
                screened=row["screened"],
            )
        )
    return new


def outcomes(x, y):
    return "withheld" if x is None else "right" if x == y else "wrong"


def compare(items):
    changes = {}
    for name in ALL:
        table = Counter()
        shifts = 0
        for r in items:
            a, b = r["original"][name], r["extended"][name]
            table[outcomes(a, r["target"]) + "_" + outcomes(b, r["target"])] += 1
            shifts += int(a != b)
        changes[name] = dict(
            tally=dict(Counter(outcomes(r["extended"][name], r["target"]) for r in items)),
            changed=shifts,
            transitions=dict(table),
            distinct_decisions=sum(
                r["original"][name] is not None
                and r["extended"][name] is not None
                and r["original"][name] != r["extended"][name]
                for r in items
            ),
        )
    return dict(
        n=len(items),
        methods=changes,
        original_literal=sum(r["label"] == r["greedy"].strip() for r in items),
        extended_literal=sum(r["label"] == r["new_text"].strip() for r in items),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--geometry", type=Path)
    args = p.parse_args()
    data = combine(args.geometry)
    results = dict(
        all=compare(data),
        screened=compare([r for r in data if r["screened"]]),
        clip_note=compare([r for r in data if "c" in r["flags"]]),
    )
    publish(WIDE / "metrics.json", json.dumps(results, indent=2, sort_keys=True) + "\n")
    print(
        "Exact transcripts", results["all"]["original_literal"], results["all"]["extended_literal"]
    )
    for name, entry in results["all"]["methods"].items():
        print(name, entry["tally"], entry["distinct_decisions"])
    for r in data:
        if any(r["original"][k] not in (None, r["target"]) for k in ("ownership", "conditional")):
            print(
                r["label"],
                r["greedy"],
                r["new_text"],
                r["extended"]["ownership"],
                r["extended"]["conditional"],
            )
