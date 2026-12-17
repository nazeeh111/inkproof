"""Exploratory investigation after the registered run. No changes to primary scores."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import cv2
import pypdfium2 as pdf

from .cases import HERE, SCALE, encode, prepare, sha
from .observations import STATUS, pad, relations, words
from .run import verify_lock


def iou(a, b):
    x = max(0, min(a.x1, b.x1) - max(a.x0, b.x0))
    y = max(0, min(a.y1, b.y1) - max(a.y0, b.y0))
    return x * y / (a.w * a.h + b.w * b.h - x * y)


def extends(ink, token, original):
    """Ink extends vertically beyond its own rectangle and intersects another source box."""
    box = original[token]
    return (ink.y0 < box.y0 or ink.y1 > box.y1) and any(
        iou(ink, other) > 0 for key, other in original.items() if key != token
    )


def check_rows(layout, image, region, claims, findings):
    height, width = image.shape
    original = {k: layout._Box(*b) for k, b in region.boxes.items()}
    padded = {k: pad(k, b, width, height) for k, b in original.items()}
    trials = [list(relations(cross))[2] for cross in region.crosses]
    raw = layout.inspect_layout(image, words(original), trials)
    stress = layout.inspect_layout(image, words(padded), trials)
    for cross, rel, src, aug in zip(region.crosses, trials, raw, stress, strict=True):
        row = claims[cross[0]]
        for obs, arm in [(src, "source"), (aug, "padded")]:
            if STATUS[obs["status"]] != row[arm]["ink"][2]:
                raise ValueError("Wrong-row replay disagrees with the archived decision")
        ids = rel["ids"]
        boxes = aug["evidence"]["ink_boxes"][:2]
        both = all(
            b is not None and extends(layout._Box(*b), k, original)
            for b, k in zip(boxes, ids[:2], strict=True)
        )
        findings["both_extend"] += int(both)
        if aug["status"] != "supported":
            continue
        findings["wrong_row_supported"] += 1
        findings["supported_both_extend"] += int(both)
        heights = []
        for obs, arm in [(src, "source"), (aug, "padded")]:
            evidence = obs["evidence"]
            h = max(b[3] - b[1] for b in evidence["ink_boxes"][:2])
            heights.append(h)
            findings[arm + "_offset_in_heights"].append(evidence["row_offset_px"] / h)
        findings["height_ratio"].append(heights[1] / heights[0])
        # Keep the same wrong claim and raster. Restore only the indicated word boxes.
        for label, subset in (
            ("value", ids[:1]),
            ("row", ids[1:2]),
            ("column", ids[2:]),
            ("value_and_row", ids[:2]),
        ):
            restored = {**padded, **{token: original[token] for token in subset}}
            obs = layout.inspect_layout(image, words(restored), [rel])[0]
            findings["restore_" + label][obs["status"]] += 1


def check_omission(layout, image, region, recorded):
    frame = layout._union([layout._Box(*b) for b in region.boxes.values()])
    boxes = {
        k: layout._Box(a - frame.x0, b - frame.y0, c - frame.x0, d - frame.y0)
        for k, (a, b, c, d) in region.boxes.items()
    }
    token = region.crosses[0][0]
    target = boxes[token]
    out = {}
    for phase in ("complete", "deleted"):
        if phase == "deleted":
            del boxes[token]
        rows = layout.inspect_layout(frame.crop(image), words(boxes), [], coverage=True)
        alerts = [
            layout._Box(*o["box"])
            for o in rows
            if o["kind"] == "unclaimed" and o["status"] == "flag"
        ]
        saved = recorded[phase]["ink"]
        n = sum(iou(target, a) >= 0.5 for a in alerts)
        if (n, len(alerts)) != (saved["localized"], saved["flags"]):
            raise ValueError("Coverage replay disagrees with the archived decisions")
        if phase == "complete" and alerts:
            out["complete_flags"] = len(alerts)
            out["complete_with_no_box_overlap"] = sum(
                all(iou(a, b) == 0 for b in boxes.values()) for a in alerts
            )
        if phase == "deleted" and not n:
            out["miss_ious"] = sorted(round(iou(target, a), 6) for a in alerts)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    layout = verify_lock()
    inventory, regions = prepare(args.data)
    if encode(inventory) != (HERE / "eligibility.json").read_bytes():
        raise ValueError("Eligibility differs from the locked set")
    runtime = json.loads((args.results / "runtime.json").read_bytes())
    if runtime["lock_sha256"] != sha((HERE / "lock.json").read_bytes()):
        raise ValueError("Unexpected lock in results")

    def read(name, key):
        rows = (args.results / name).read_bytes().splitlines()
        return {r[key]: r for r in map(json.loads, rows)}

    claims = read("claims.jsonl", "center")
    deletions = read("omissions.jsonl", "table")
    findings = {
        "wrong_row_supported": 0,
        "both_extend": 0,
        "supported_both_extend": 0,
        "height_ratio": [],
        "source_offset_in_heights": [],
        "padded_offset_in_heights": [],
        "restore_value": Counter(),
        "restore_row": Counter(),
        "restore_column": Counter(),
        "restore_value_and_row": Counter(),
    }
    anomalies = {}
    for region in regions:
        with pdf.PdfDocument(region.path) as doc:
            page = doc[region.page - 1]
            try:
                bitmap = page.render(scale=SCALE, grayscale=True)
                try:
                    image = bitmap.to_numpy().copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
        check_rows(layout, image, region, claims, findings)
        recorded = deletions[region.key]
        if recorded["complete"]["ink"]["flags"] or not recorded["deleted"]["ink"]["localized"]:
            anomalies[region.key] = check_omission(layout, image, region, recorded)
    for key in ("height_ratio", "source_offset_in_heights", "padded_offset_in_heights"):
        findings["median_" + key] = round(median(findings.pop(key)), 6)
    print(encode({"padded_row_slip": findings, "coverage_exceptions": anomalies}).decode(), end="")


if __name__ == "__main__":
    main()
