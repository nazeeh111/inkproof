"""Reproduce or audit the CORD supplemental test. Requires Pillow and Python 3.10+."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
ARCHIVE = "2dd48e2cc1412d4cdcb41314f1ccad70901fc0c3f8126f7cf1554ed3fab3a900"
REFERENCE = "a940a7f3f5af0dbed914c7b009c2f887c2b2e09e2b59d9de712244bfe9bda42e"
UPSTREAM = (
    "https://raw.githubusercontent.com/Nextia-Intelligence/nextia-learning-labs/"
    "efb3a7c9e2c79c07b45e72cf06ccad16525e5308/C13/read-real-receipts/data/"
    "cord-v2-test-sample.zip"
)
PREFIX = "cord-v2-test-sample/"
LITERAL = re.compile(r"[-+−]?[0-9]+(?:[.,][0-9]+)*")
CATEGORIES = ("price", "itemsubtotal", "cnt")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check(condition: bool, message: str):
    if not condition:
        raise ValueError(message)


def envelope(quad, original, size):
    """Enclose the four source corners with outward rounding in the destination."""
    lo, hi = [], []
    for axis, old, new in zip("xy", original, size, strict=True):
        v = [quad[f"{axis}{k}"] for k in range(1, 5)]
        check(all(type(t) is int for t in v), "Unexpected non-integer source coordinates")
        lo.append(max(0, min(v) * new // old))
        hi.append(min(new, (max(v) * new + old - 1) // old))
    return lo + hi


def select(record, counts):
    labels = record["ground_truth"]
    if isinstance(labels, str):
        labels = json.loads(labels)
    meta = labels["meta"]
    orig = [meta["image_size"]["width"], meta["image_size"]["height"]]
    check(orig == record["original_size"], "Original dimension mismatch")
    check(meta["split"] == "test" and meta["version"].startswith("2."), "Wrong CORD split")
    check(meta["image_id"] == record["cord_image_id"], "Image and label ID mismatch")
    selected = []
    for line_id, line in enumerate(labels["valid_line"]):
        category = line["category"]
        for word_id, word in enumerate(line["words"]):
            counts["candidates"] += 1
            text = word["text"]
            if not category.endswith(CATEGORIES):
                counts["other_category"] += 1
                continue
            if not LITERAL.fullmatch(text):
                counts["other_literal"] += 1
                continue
            if "quad" not in word:
                counts["invalid_geometry"] += 1
                continue
            box = envelope(word["quad"], orig, record["size"])
            if box[0] >= box[2] or box[1] >= box[3]:
                counts["invalid_geometry"] += 1
                continue
            selected.append(
                {
                    "id": f"l{line_id:03}w{word_id:02}",
                    "text": text,
                    "box": box,
                    "quad": word["quad"],
                    "category": category,
                    "source_key": word["is_key"],
                }
            )
    return selected


def records(path: Path):
    data = path.read_bytes()
    check(digest(data) == ARCHIVE, "Wrong source archive")
    with ZipFile(io.BytesIO(data)) as z:
        hashes = z.read(PREFIX + "SHA256SUMS").decode().splitlines()
        for row in hashes:
            sha, name = row.split("  ", 1)
            check(digest(z.read(PREFIX + name)) == sha, f"Invalid source member {name}")
        lines = z.read(PREFIX + "labels.jsonl").splitlines()
        check(len(lines) == 100, "Expected the full 100-receipt test split")
        for i, line in enumerate(lines):
            record = json.loads(line)
            key = f"cord-test-{i:03}"
            check(
                record["id"] == key and record["cord_image_id"] == i,
                "Unexpected receipt order",
            )
            check(record["file"] == f"images/{key}.jpg", "Unexpected image path")
            jpeg = z.read(PREFIX + record["file"])
            with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as im:
                check(list(im.size) == record["size"], f"Unexpected resolution for {key}")
                yield record, digest(jpeg), im.convert("L")


def masked(gray, words):
    """Keep exact grayscale values at every selected coordinate, including any overlap."""
    result = Image.new("L", gray.size, 255)
    for word in words:
        box = tuple(word["box"])
        result.paste(gray.crop(box), box)
    return result


def serialize(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def observations(pages):
    fields = [w for p in pages for w in p["words"]]
    heights = sorted(w["box"][3] - w["box"][1] for w in fields)
    return {
        "receipts": len(pages),
        "receipts_resized": sum(p["resized"] for p in pages),
        "fields": len(fields),
        "fields_resized": sum(len(p["words"]) for p in pages if p["resized"]),
        "fields_with_comma": sum("," in w["text"] for w in fields),
        "fields_with_period": sum("." in w["text"] for w in fields),
        "fields_with_leading_zero": sum(
            len(w["text"]) > 1 and w["text"].startswith("0") for w in fields
        ),
        "key_flag": sum(w["source_key"] == 1 for w in fields),
        "category_counts": dict(Counter(w["category"] for w in fields)),
        "literal_length_counts": dict(Counter(str(len(w["text"])) for w in fields)),
        "height_px_min_median_max": [
            heights[0],
            (heights[(len(heights) - 1) // 2] + heights[len(heights) // 2]) / 2,
            heights[-1],
        ],
    }


def rebuild(archive, out):
    check(not out.exists() or not any(out.iterdir()), "Choose an empty output directory")
    (out / "images").mkdir(exist_ok=False, parents=True)
    pages, counts = [], Counter(invalid_geometry=0)
    for record, sha, gray in records(archive):
        words = select(record, counts)
        key = record["id"]
        image = masked(gray, words)
        name = f"images/{key}.png"
        image.save(out / name, compress_level=6)
        pages.append(
            {
                "id": key,
                "family": "cord-v2",
                "split": "supplement",
                "reference": "publisher-crowd-annotation",
                "image": name,
                "sha256": digest((out / name).read_bytes()),
                "pixels_sha256": digest(image.tobytes()),
                "source": UPSTREAM,
                "source_member": PREFIX + record["file"],
                "source_sha256": sha,
                "original_size": record["original_size"],
                "size": record["size"],
                "resized": record["size"] != record["original_size"],
                "words": words,
            }
        )
    raw = "".join(map(serialize, pages)).encode()
    (out / "pages.jsonl").write_bytes(raw)
    info = {
        "archive_sha256": ARCHIVE,
        "catalog_sha256": digest(raw),
        "selection": dict(counts),
        **observations(pages),
    }
    (out / "summary.json").write_text(
        json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )


def audit(root, archive=None):
    raw = (root / "pages.jsonl").read_bytes()
    info = json.loads((root / "summary.json").read_bytes())
    check(
        info["catalog_sha256"] == digest(raw) and info["archive_sha256"] == ARCHIVE,
        "Digest mismatch",
    )
    pages = [json.loads(row) for row in raw.splitlines()]
    check(len(pages) == 100, "Expected 100 receipts")
    # Pin labels, dimensions, source provenance and decoded raster hashes
    # independently of any machine-specific PNG compression differences.
    evidence = [{k: v for k, v in p.items() if k != "sha256"} for p in pages]
    check(digest(serialize(evidence).rstrip("\n").encode()) == REFERENCE, "Wrong frozen evidence")
    check(
        info["selection"]
        == {"candidates": 2356, "invalid_geometry": 0, "other_category": 791, "other_literal": 641},
        "Unexpected selection counts",
    )
    overlaps = Counter()
    low_contrast = 0
    tilted = 0
    measured = observations(pages)
    check({k: info[k] for k in measured} == measured, "Summary mismatch")
    counts = Counter(invalid_geometry=0)
    originals = records(archive) if archive else None
    for i, p in enumerate(pages):
        key = f"cord-test-{i:03}"
        name = f"images/{key}.png"
        check(
            p["id"] == key and p["image"] == name and p["family"] == "cord-v2",
            "Catalog mismatch",
        )
        check(
            p["source"] == UPSTREAM and p["source_member"] == PREFIX + f"images/{key}.jpg",
            "Bad pointer",
        )
        check(p["resized"] == (p["size"] != p["original_size"]), "Bad resolution status")
        data = (root / name).read_bytes()
        check(digest(data) == p["sha256"], f"PNG mismatch for {key}")
        words = p["words"]
        check(len(set(w["id"] for w in words)) == len(words), "Repeated word ID")
        for w in words:
            check(
                w["category"].endswith(CATEGORIES) and LITERAL.fullmatch(w["text"]),
                "Unexpected field",
            )
            check(
                w["box"] == envelope(w["quad"], p["original_size"], p["size"]),
                "Wrong projection",
            )
            x, y, r, b = w["box"]
            check(
                0 <= x < r <= p["size"][0] and 0 <= y < b <= p["size"][1],
                "Invalid field geometry",
            )
            q = w["quad"]
            dx = (q["x2"] - q["x1"]) * p["size"][0] / p["original_size"][0]
            dy = (q["y2"] - q["y1"]) * p["size"][1] / p["original_size"][1]
            tilted += abs(math.degrees(math.atan2(dy, dx))) > 5
        touching = set()
        for a, b in combinations(words, 2):
            l1, t1, r1, b1 = a["box"]
            l2, t2, r2, b2 = b["box"]
            if min(r1, r2) > max(l1, l2) and min(b1, b2) > max(t1, t2):
                touching.update((a["id"], b["id"]))
                overlaps["pairs"] += 1
        overlaps["words"] += len(touching)
        overlaps["pages"] += bool(touching)
        with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
            check(
                im.mode == "L" and list(im.size) == p["size"],
                "Displayed size or mode mismatch",
            )
            check(digest(im.tobytes()) == p["pixels_sha256"], "Pixels changed")
            for w in words:
                dark, light = im.crop(tuple(w["box"])).getextrema()
                low_contrast += light - dark < 32
            check(
                not ImageChops.difference(im, masked(im, words)).getbbox(),
                "Unselected pixels in release",
            )
            if originals:
                rec, sha, gray = next(originals)
                check(rec["id"] == p["id"] and sha == p["source_sha256"], "JPEG mismatch")
                check(select(rec, counts) == words, "Reference label or word box mismatch")
                for w in words:
                    box = tuple(w["box"])
                    check(
                        im.crop(box).tobytes() == gray.crop(box).tobytes(),
                        "Source evidence changed",
                    )
    if originals:
        check(dict(counts) == info["selection"], "Exclusion counts changed")
    print(
        f"Verified {len(pages)} receipts and {info['fields']} fields"
        + (" against the source archive." if archive else " in the release.")
    )

    print(
        f"Overlapping boxes involve {overlaps['words']} fields ({overlaps['pairs']} pairs) on {overlaps['pages']} receipts."
    )
    print(
        f"{tilted} top edges exceed 5 degrees in absolute angle. {low_contrast} fields span <32 grayscale levels."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, help="Pinned zip for independent image/label checks"
    )
    parser.add_argument("--out", type=Path, help="Recreate image and catalog files here")
    parser.add_argument("--root", type=Path, default=ROOT, help="Audit another release")
    options = parser.parse_args()
    if options.out:
        if not options.archive:
            parser.error("--out requires --archive")
        rebuild(options.archive, options.out)
    audit(options.out or options.root, options.archive)
