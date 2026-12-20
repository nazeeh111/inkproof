"""Post-analysis of a horizontal expansion by half the aperture height.

Keep every field and all original pixel values. Only coordinates and
identifiers enter window construction. All decisions are made separately.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from PIL import Image

from .evaluate import DATA, KEY, RESULT, lines, require
from .predict import encode, sha


def bounds(old, page_width):
    x, y, r, b = old
    step = (b - y) // 2
    box = [max(0, x - step), y, min(r + step, page_width), b]
    inner = [x - box[0], 0, r - box[0], b - y]
    return box, inner


def extend(cache, out):
    catalog = lines(DATA / "blind/inputs.jsonl")
    ref = DATA / "sealed/labels.jsonl"
    require(sha(ref) == KEY, "Incorrect source catalog")
    by_scan = defaultdict(list)
    for r in lines(ref):
        by_scan[r["scan"]].append((r["id"], r["box"], r["pixels_sha256"]))
    pages = {
        r["scan"]: r for r in json.loads((DATA / "sealed/originals.json").read_text())["scans"]
    }
    out.mkdir(exist_ok=True, parents=True)
    (out / "images").mkdir(exist_ok=True)
    coords = {}
    for name, batch in by_scan.items():
        src = cache / (name + ".jpg")
        require(sha(src) == pages[name]["sha256"], "Wrong page " + name)
        with Image.open(src) as im:
            page = im.convert("L")
        require(
            sha256(page.tobytes()).hexdigest() == pages[name]["grayscale_sha256"],
            "Wrong source grid",
        )
        for key, box, h in batch:
            extended, inner = bounds(box, page.width)
            crop = page.crop(extended)
            require(sha256(crop.crop(inner).tobytes()).hexdigest() == h, "Central mismatch")
            target = out / "images" / (key + ".png")
            if target.exists():
                with Image.open(target) as old:
                    require(
                        old.size == crop.size and old.tobytes() == crop.tobytes(), "Changing crop"
                    )
            else:
                crop.save(target)
            coords[key] = dict(id=key, scan=name, inner=inner, box=extended, sha256=sha(target))
        print("Verified source", name, flush=True)
    for name, items in (("coordinates", [coords[q["id"]] for q in catalog]), ("inputs", catalog)):
        content = "".join(encode(r) + "\n" for r in items)
        path = out / (name + ".jsonl")
        if path.exists():
            require(path.read_text() == content, "Different manifest")
        else:
            path.write_text(content)
    print("Inputs", sha(out / "inputs.jsonl"))


def check_context(path):
    extra = lines(path / "coordinates.jsonl")
    ref = {r["id"]: r for r in lines(DATA / "sealed/labels.jsonl")}
    pages = {
        r["scan"]: r for r in json.loads((DATA / "sealed/originals.json").read_text())["scans"]
    }
    roster = lines(DATA / "blind/inputs.jsonl")
    require(lines(path / "inputs.jsonl") == roster, "Wrong roster")
    for r, c in zip(roster, extra, strict=True):
        old = ref.pop(r["id"])
        file = path / r["image"]
        require(
            r["id"] == c["id"] and sha(file) == c["sha256"] and c["scan"] == old["scan"],
            "Wrong crop",
        )
        box, inner = bounds(old["box"], pages[old["scan"]]["shape"][0])
        require(c["box"] == box and c["inner"] == inner, "Unexpected enlargement")
        with Image.open(file) as im:
            require(
                im.size == (box[2] - box[0], box[3] - box[1]) and im.mode == "L",
                "Unexpected context",
            )
            require(
                sha256(im.crop(inner).tobytes()).hexdigest() == old["pixels_sha256"],
                "Center changed",
            )
    require(not ref, "Missing positions")
    print("All", len(extra), "native centers preserved")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", type=Path, default=RESULT / "context")
    args = p.parse_args()
    if args.cache:
        extend(args.cache, args.out)
    check_context(args.out)
