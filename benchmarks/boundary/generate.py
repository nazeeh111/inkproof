"""Build the coordinate-only recognition job and separate intervention key."""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
from collections import Counter
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ..trials import controlled, read_corpus

DIGEST = "1c79e5352d1ef560dc89410b80cd9921c5c2e5033c694beeed524c8211392792"
ARMS = ("point", "halo", "dust")
ROOT = Path(__file__).resolve().parents[2]


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def check():
    for name, h in json.loads(Path(__file__).with_name("lock.json").read_text()).items():
        if digest(ROOT / name) != h:
            raise ValueError("Boundary study input changed: " + name)


def write(p, records):
    p.write_text(
        "".join(
            json.dumps(
                r, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True
            )
            + "\n"
            for r in records
        ),
        encoding="utf8",
    )


def clip(arr, rect):
    x, y, r, b = rect
    return arr[y:b, x:r]


def tight(a):
    y, x = np.nonzero(a)
    return [int(x.min()), int(y.min()), int(x.max() + 1), int(y.max() + 1)]


def derive(patch, text, key):
    """Extract a fractional subclaim and binary silhouettes without InkProof."""
    parts = re.fullmatch(r"([0-9]*)([.·])([0-9]+)", text)
    if not parts:
        return "format"
    before, symbol, after = parts.groups()
    t, mask = cv2.threshold(patch, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    runs = np.flatnonzero(np.diff(np.pad(mask.any(axis=0).astype(int), 1))).reshape(-1, 2)
    if len(runs) != len(text):
        return "spans"
    j = len(before)
    spans = []
    for start, r in runs:
        a, top, b, d = tight(mask[:, start:r])
        spans.append([int(start) + a, top, int(start) + b, d])
    tall = [d - t for i, (_, t, _, d) in enumerate(spans) if i != j]
    h = max(tall)
    if h < 12 or min(tall) < h * 0.60:
        return "digits"
    left, y, right, bottom = spans[j]
    w, m = right - left, bottom - y
    stamp = mask[y:bottom, left:right]
    if not (
        min(w, m) >= 2
        and max(w, m) <= h * 0.42
        and 0.5 <= w / m <= 2
        and cv2.connectedComponents(stamp, connectivity=8)[0] == 2
    ):
        return "point"
    # The triplet is made on an identical grid with fixed tight boxes.
    a, top, b, d = tight(mask[:, left:])
    rect = [left + a, top, left + b, d]
    original = clip(mask, rect).astype(bool)
    digits = original.copy()
    digits[:, :w] = False
    x0, t0, r0, b0 = tight(digits)
    center = (y + bottom) * 0.5 - top
    if not (t0 == 0 and b0 == len(digits) and y - top > m and x0 > w):
        return "overlap"
    if not (0.22 * len(digits) <= center <= 0.78 * len(digits)):
        return "vertical"
    ring = (cv2.dilate(digits.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~digits
    ring[:, :x0] = False
    pool = np.flatnonzero(ring).tolist()
    amount = int(stamp.sum())
    if len(pool) < amount:
        return "halo"
    sample = random.Random("inkproof-boundary-v1-" + key).sample(pool, amount)
    blank = np.where(digits, 0, 255).astype(np.uint8)
    pos = blank.copy()
    pos[original & ~digits] = 170
    halo = blank.copy()
    halo.flat[sample] = 170
    dust = blank.copy()
    dust[:m, :w][stamp > 0] = 170
    triplet = {"point": pos, "halo": halo, "dust": dust}
    for arr in triplet.values():
        if not np.array_equal(np.sort(pos.ravel()), np.sort(arr.ravel())):
            raise RuntimeError("Changed a histogram")
    info = dict(
        id=key,
        offset=rect,
        mark=[0, y - top, w, bottom - top],
        gray_pixels=amount,
        threshold=int(t),
        symbol=symbol,
        digits=after,
        sample=sample,
    )
    return info, triplet


def generate(catalog: Path, output: Path):
    check()
    if digest(catalog) != DIGEST:
        raise ValueError("Expected the registered catalog")
    cv2.setNumThreads(1)
    output.mkdir(parents=True, exist_ok=True)
    (output / "images").mkdir(exist_ok=True)
    pages, ledger, exclusions = [], [], Counter()
    for page in read_corpus(catalog):
        key = page["id"]
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", key):
            raise ValueError("Invalid page id")
        src = catalog.parent / page["image"]
        target = output / "images" / (key + ".png")
        shutil.copyfile(src, target)
        raw = np.asarray(Image.open(src).convert("L"))
        claims = controlled(page)
        eligible = {w["id"] for w in claims}
        pages.append(
            dict(
                id=key,
                image=target.relative_to(output).as_posix(),
                sha256=digest(target),
                words=[dict(id=w["id"], box=w["box"]) for w in claims],
            )
        )
        derivations = []
        for w in page["words"]:
            q = w["id"]
            pair = derive(clip(raw, w["box"]), w["text"], q) if q in eligible else "grammar"
            if isinstance(pair, str):
                exclusions[pair] += 1
                ledger.append(dict(page=key, id=q, excluded=pair))
            else:
                derivations.append(pair)
        if not derivations:
            continue
        h = max(len(t["point"]) for _, t in derivations) + 12
        w = max(t["point"].shape[1] for _, t in derivations) + 12
        count = len(derivations)
        ncol = min(8, count)
        rows = (count + ncol - 1) // ncol
        sheets = {a: np.full((rows * h, ncol * w), 255, np.uint8) for a in ARMS}
        boxes = []
        for i, (m, triplet) in enumerate(derivations):
            hh, ww = triplet["point"].shape
            left = (i % ncol) * w + (w - ww) // 2
            top = (i // ncol) * h + (h - hh) // 2
            box = [left, top, left + ww, top + hh]
            for a, arr in triplet.items():
                clip(sheets[a], box)[:] = arr
            boxes.append(dict(id=m["id"], box=box))
            ledger.append(dict(page=key, box=box, **m))
        for arm, sheet in sheets.items():
            target = output / "images" / (key + "-" + arm + ".png")
            Image.fromarray(sheet).save(target)
            pages.append(
                dict(
                    id=target.stem,
                    image=target.relative_to(output).as_posix(),
                    sha256=digest(target),
                    words=boxes,
                )
            )
    write(output / "coordinates.jsonl", pages)
    write(output / "key.jsonl", ledger)
    summary = dict(
        candidates=len(ledger),
        triplets=len(ledger) - sum(exclusions.values()),
        excluded=dict(exclusions),
        pages=len(pages),
        reads=sum(len(p["words"]) for p in pages),
    )
    print(summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.catalog, args.output)
