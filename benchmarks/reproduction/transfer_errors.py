"""Post hoc explanations of the two transfer failures. No changes to scoring."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkproof.segments import segment

from ..study.metrics import ranking
from .transfer import ROOT, read

B = ROOT / "benchmarks"
R = B / "results"


def normalize(string):
    return string.replace("·", ".")


def dot_compare(rows):
    result = {}
    natural = [r for r in rows if r["track"] == "controlled"]
    errors = [r["truth"] != r["claim"] for r in natural]
    for reader in ("ppocr", "tesseract"):

        def agrees(row, reader=reader):
            return normalize(row["reads"][reader]) == normalize(row["claim"])

        ranking_scores = [
            (-1 if agrees(r) else 1) * (r["confidence"][reader] or 0) for r in natural
        ]
        result[reader] = dict(
            literal=sum(r["reads"][reader] == r["truth"] for r in natural),
            normalized=sum(normalize(r["reads"][reader]) == normalize(r["truth"]) for r in natural),
            ap_on_original_claims=ranking(errors, ranking_scores)["ap"],
            wrong_without_mark=sum(
                r["reads"][reader] == normalize(r["truth"]).replace(".", "") for r in natural
            ),
            mismatches=sum(not agrees(r) for r in natural),
        )
    return result


def geometry(point, marked):
    x, y, r, b = point["box"]
    # Reproduce the baseline and height on the border-expanded aperture.
    # All gray mass belongs to the stamped component in this arm.
    a = marked[y - 1 : b + 1, x - 1 : r + 1]
    fg = (a == 0).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(fg, 8)
    stats = stats[1:]
    tall = stats[:, 3][stats[:, 4] >= max(2, 0.13 * stats[:, 4].max())]
    height = int(np.percentile(tall, 85))
    baseline = int(
        np.median(
            (stats[:, 1] + stats[:, 3])[
                (stats[:, 3] >= height * 0.72) & (stats[:, 4] >= max(1, round(height**2 * 0.0035)))
            ]
        )
    )
    yy, xx = np.nonzero(a == 170)
    lo, hi = int(yy.min()), int(yy.max() + 1)
    width = int(xx.max() - xx.min() + 1)
    vertical = (baseline - (lo + hi) / 2) / height
    # Test only the two position checks here. Earlier and later checks
    # can rule out a mark even if these two conditions are met.
    band = (
        abs(hi - baseline) <= 0.16 * height
        or abs((lo + hi) / 2 - baseline + 0.43 * height) < 0.16 * height
    )
    narrow = width <= 0.28 * height
    hit = point["methods"]["guarded"]["status"] == "flag"
    if hit and not (band and narrow):
        raise ValueError("An alert fell outside the reconstructed gates")
    return (
        "inside" if band else "outside",
        "narrow" if narrow else "wide",
        "hit" if hit else "other",
    ), vertical


def boundary(sheets):
    rows = read(R / "boundary/fields.jsonl")
    table = Counter()
    heights = []
    for p in sorted({r["page"] for r in rows}):
        sheet = np.asarray(Image.open(sheets / (p + "-point.png")).convert("L"))
        for r in rows:
            if r["page"] == p and r["track"] == "point":
                key, value = geometry(r, sheet)
                table[" ".join(key)] += 1
                heights.append(value)
    return dict(
        heights=np.percentile(heights, [0, 25, 50, 75, 100]).tolist(),
        gates=dict(table),
        punctuation_equivalence=dot_compare(rows),
    )


def decimal():
    records = read(R / "decimal/fields.jsonl")
    pages = {
        p["id"]: np.asarray(Image.open(B / "atmosphere" / p["image"]).convert("L"))
        for p in read(B / "atmosphere/pages.jsonl")
    }
    table = Counter()
    examples = []
    for row in records:
        if "." not in row["truth"]:
            continue
        x, y, r, b = row["box"]
        crop = pages[row["page"]][y:b, x:r]
        strip = segment(crop)
        mark = row["truth"].index(".")
        shape = strip.marks[mark].kind if len(strip.marks) == 6 else "unaligned"
        z = row["methods"]["ppocr"]["table"]
        candidate = z["proposal"]
        proposal = "unresolved"
        if candidate == row["truth"].replace(".", "+"):
            proposal = "plus"
        elif candidate == row["truth"]:
            proposal = "exact"
        table[
            " ".join([shape, z["status"], proposal, "suggest" if z["suggestion"] else "withhold"])
        ] += 1
        if z["suggestion"] and len(examples) < 4:
            examples.append([row["page"], row["id"], row["truth"], z["suggestion"], row["box"]])
    return dict(group_counts=dict(table), suggestions=examples)


if __name__ == "__main__":
    pa = argparse.ArgumentParser(description=__doc__)
    pa.add_argument("sheets", type=Path, help="Generated Fort William images directory")
    cv2.setNumThreads(1)
    print(
        json.dumps(
            dict(boundary=boundary(pa.parse_args().sheets), decimal=decimal()),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
