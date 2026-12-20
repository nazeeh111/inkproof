"""Classify two neighboring regions one image at a time, without reading symbols."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof.layout import inspect_layout
from inkproof.relative import script_position

HERE = Path(__file__).resolve().parent
CLASSES = ("super", "sub", "baseline")


def check():
    root = HERE.parents[1]
    for name, digest in json.loads((HERE / "lock.json").read_bytes()).items():
        if sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Changed implementation " + name)


def existing(src, boxes):
    words = [dict(id=str(i), text="", box=b) for i, b in enumerate(boxes)]
    relations = [dict(kind="script", ids=["0", "1"], position=p) for p in CLASSES]
    result = inspect_layout(src, words, relations)
    supported = [t for t, s in zip(CLASSES, result, strict=True) if s["status"] == "supported"]
    if len(supported) > 1 or any(
        s["status"] not in ("flag", "supported", "abstain") for s in result
    ):
        raise ValueError("Incoherent layout observations")
    return supported[0] if supported else None


def simple(src, boxes):
    # The box-only prediction gives identical answers within matched sets.
    def decide(y, h):
        shift = (y[0] - y[1]) / h
        return "super" if shift >= 0.18 else "sub" if shift <= -0.18 else "baseline"

    centers = [(b[1] + b[3]) / 2 for b in boxes]
    y0, y1 = boxes[0][1::2]
    bbox = decide(centers, y1 - y0)
    top = []
    bottom = []
    center = []
    for x, y, r, b in boxes:
        lines, cols = np.nonzero(src[y:b, x:r] <= 128)
        if not len(cols):
            return dict(box=bbox, centroid=None, midpoint=None, bottom=None)
        top.append(y + int(lines.min()))
        bottom.append(y + int(lines.max()) + 1)
        center.append(y + float(lines.mean()) + 0.5)
    h = bottom[0] - top[0]
    return dict(
        box=bbox,
        centroid=decide(center, h),
        bottom=decide(bottom, h),
        midpoint=decide([(t + b) / 2 for t, b in zip(top, bottom, strict=True)], h),
    )


def evaluate(src, boxes):
    decisions = simple(src, boxes)
    decisions["layout"] = existing(src, boxes)
    evidence = None
    for name, levels, cost in [
        ("order", (80, 176), 2),
        ("thresholds", (80, 176), 0),
        ("nominal", (128, 128), 0),
        ("edits", (128, 128), 2),
    ]:
        if boxes[0][2] > boxes[1][0]:
            decisions[name] = None
            continue
        r = script_position(src, *boxes, levels=levels, budget=cost, detail=False)
        decisions[name] = r["position"]
        if name == "order":
            evidence = r
    return decisions, evidence


def predict(folder, track, out):
    records = list(map(json.loads, (folder / f"{track}.jsonl").read_bytes().splitlines()))
    seen = set()
    start = perf_counter()
    cpu = process_time()
    with (out / f"{track}.jsonl").open("x") as stream:
        for a in records:
            key = a["id"]
            if set(a) != {"id", "boxes"} or not key or Path(key).name != key or key in seen:
                raise ValueError("Expected unique anonymous field")
            seen.add(key)
            path = folder / "images" / (key + ".png")
            with Image.open(path) as im:
                src = np.asarray(im.convert("L"))
            decisions, evidence = evaluate(src, a["boxes"])
            row = dict(
                id=key,
                sha256=sha256(path.read_bytes()).hexdigest(),
                boxes=a["boxes"],
                predictions=decisions,
                evidence=evidence,
            )
            print(
                json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":")), file=stream
            )
    return dict(calls=len(records), elapsed=perf_counter() - start, cpu=process_time() - cpu)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    check()
    cv2.setNumThreads(1)
    args.output.mkdir(exist_ok=False, parents=True)
    data = {t: predict(args.folder, t, args.output) for t in ("blind", "native")}
    (args.output / "runtime.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
