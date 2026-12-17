"""Post hoc check for connected foreground retained in more than one supported box."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import cv2
import numpy as np
import pypdfium2 as pdf

from .cases import HERE, SCALE, encode, prepare, sha
from .guard import prepare_eu
from .observations import pad, relations


def inspect(image, boxes, claims, reference):
    """Look for shared components among boxes in claims still supported by the guard."""
    from inkproof import ownership

    active = {token for ids in claims for token in ids}
    tallies = np.zeros(image.shape, dtype=np.uint16)
    marks = {}
    for token, box, shared in ownership._overlaps(boxes, active):
        _, ink = cv2.threshold(box.crop(image), 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        if not ink[shared].any():
            continue
        n, labels = cv2.connectedComponents(ink, connectivity=8)
        kept = np.zeros(n, dtype=bool)
        kept[labels[~shared]] = True
        kept[0] = False
        owned = kept[labels]
        box.crop(tallies)[:] += owned & shared
        marks[token] = (labels, owned)
    duplicate = tallies >= 2
    if not duplicate.any():
        return {}, set()

    # A straight dark run is a candidate table rule. It cannot identify text by itself.
    span = max(49, 2 * round(2 * median(b.h for b in boxes.values())) + 1)
    dark = (image < 128).astype(np.uint8)
    run = np.zeros_like(dark)
    for shape in ((1, span), (span, 1)):
        run |= cv2.morphologyEx(
            dark,
            cv2.MORPH_OPEN,
            np.ones(shape, np.uint8),
            borderType=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
    both, ruling, touched, merged = set(), set(), set(), set()
    for token, (labels, owned) in marks.items():
        b = boxes[token]
        disputed = np.unique(labels[b.crop(duplicate) & owned])
        if not len(disputed):
            continue
        both.add(token)
        stripe = b.crop(run) > 0
        for k in disputed:
            remainder = (labels == k) & ~stripe
            if not np.any((labels == k) & stripe) or np.sum(remainder) < 6:
                continue
            ruling.add(token)
            # Diagnostic only. Use unpadded source rectangles after every guard decision.
            hit = 0
            for x0, y0, x1, y1 in reference.values():
                if x0 >= b.x1 or y0 >= b.y1 or x1 <= b.x0 or y1 <= b.y0:
                    continue
                inside = remainder[max(y0 - b.y0, 0) : y1 - b.y0, max(x0 - b.x0, 0) : x1 - b.x0]
                hit += int(inside.sum() >= 6)
            if hit:
                touched.add(token)
            if hit >= 2:
                merged.add(token)
    counts = dict(
        pixels=int(duplicate.sum()),
        boxes=len(both),
        rule_candidates=len(ruling),
        candidates_touching_source=len(touched),
        candidates_touching_multiple_sources=len(merged),
        supported_claims=sum(bool(both.intersection(ids)) for ids in claims),
        supported_claims_with_rule=sum(bool(ruling.intersection(ids)) for ids in claims),
    )
    return counts, ruling


def main():
    from inkproof import layout

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    meta = json.loads((args.results / "summary.json").read_bytes())
    if meta["lock_sha256"] != sha((HERE / "ownership-lock.json").read_bytes()):
        raise ValueError("Different ownership lock")
    eu = meta["cohort"] == "eu"
    inventory, regions = (prepare_eu if eu else prepare)(args.data, False)
    path = HERE / ("eu-eligibility.json" if eu else "eligibility.json")
    if encode(inventory) != path.read_bytes():
        raise ValueError("Unexpected input population")
    lines = (args.results / "claims.jsonl").read_bytes().splitlines()
    outcomes = {row["center"]: row for row in map(json.loads, lines)}
    totals, tables = {"source": Counter(), "padded": Counter()}, {}
    for region in regions:
        with pdf.PdfDocument(region.path) as document:
            page = document[region.page - 1]
            bitmap = page.render(scale=SCALE, grayscale=True)
            image = bitmap.to_numpy().copy()
            bitmap.close()
            page.close()
        for arm in ("source", "padded"):
            boxes = {
                k: layout._Box(
                    *(pad(k, b, image.shape[1], image.shape[0]) if arm == "padded" else b)
                )
                for k, b in region.boxes.items()
            }
            retained = [
                (rel["ids"], strict)
                for c in region.crosses
                for rel, code, strict in zip(
                    relations(c),
                    outcomes[c[0]][arm]["connected"],
                    outcomes[c[0]][arm]["exclusive"],
                    strict=True,
                )
                if code == "s"
            ]
            claims = [ids for ids, _ in retained]
            counts, ruling = inspect(image, boxes, claims, region.boxes)
            totals[arm]["all_supports"] += len(claims)
            if counts:
                counts["rule_claims_kept_by_exclusive"] = sum(
                    strict == "s" and bool(ruling.intersection(ids)) for ids, strict in retained
                )
                totals[arm].update(counts)
                tables.setdefault(region.key, {})[arm] = counts
    print(encode({"cohort": meta["cohort"], "totals": totals, "cases": tables}).decode(), end="")


if __name__ == "__main__":
    main()
