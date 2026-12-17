"""Regenerate the unlabeled reading sheets or compare a fresh set of blinded readings."""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

HERE = Path(__file__).resolve().parent


def packets():
    groups = defaultdict(list)
    with (HERE / "annotations.tsv").open(encoding="utf-8", newline="") as fh:
        for record in csv.DictReader(fh, delimiter="\t"):
            if not record["sheet"]:
                continue
            group = "q" if record["page"].startswith("quarter-") else "s"
            groups[group].append(record)
    for group, cells in sorted(groups.items()):
        cells.sort(
            key=lambda w: hashlib.sha256(
                ("inkproof-v1-annotations-" + w["id"]).encode()
            ).hexdigest()
        )
        for offset in range(0, len(cells), 48):
            sheet = f"{group}{1 + offset // 48:02d}"
            items = cells[offset : offset + 48]
            if len(items) != 48 or any(
                w["sheet"] != sheet or int(w["slot"]) != n for n, w in enumerate(items, start=1)
            ):
                raise ValueError(f"Lost correspondence on sheet {sheet}")
            yield sheet, items


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("Choose an empty directory to avoid sharing labels with the reader")
    pages = {}
    for sheet, items in packets():
        image = Image.new("RGB", (1680, 920), "#eeeeee")
        draw = ImageDraw.Draw(image)
        for i, record in enumerate(items):
            page = record["page"]
            if not re.fullmatch(r"[a-z]+-[0-9]{2}", page):
                raise ValueError("Unexpected page")
            if page not in pages:
                with Image.open(HERE / "images" / (page + ".png")) as original:
                    pages[page] = original.copy()
            region = tuple(int(record[k]) for k in ("x0", "y0", "x1", "y1"))
            crop = pages[page].crop(region)
            if sheet.startswith("q"):
                crop = ImageOps.autocontrast(crop, cutoff=(1, 1))
            x, y = (i % 4) * 420, (i // 4) * 76
            draw.rectangle((x, y, x + 417, y + 73), fill="white")
            draw.text((x + 7, y + 23), f"{i + 1:02d}", fill="#204D91", font_size=18)
            factor = min(365 / crop.width, 68 / crop.height, 3)
            size = round(crop.width * factor), round(crop.height * factor)
            magnified = crop.resize(size, Image.Resampling.NEAREST)
            image.paste(magnified, (x + 36 + (380 - size[0]) // 2, y + (74 - size[1]) // 2))
        image.save(directory / (sheet + ".png"))
    print("Prepared 20 sheets with 48 fields each. Give the reader only the numbered images.")


def compare(directory):
    counts = Counter()
    for sheet, items in packets():
        words = (directory / (sheet + ".txt")).read_text(encoding="utf-8").split()
        if len(words) != len(items):
            raise ValueError(f"{sheet} needs {len(items)} whitespace-separated readings")
        for word, record in zip(words, items, strict=True):
            if not re.fullmatch(r"[0-9.,·?]+", word):
                raise ValueError(f"Unexpected entry on {sheet}, slot {record['slot']}")
            if record["status"] != "agreed":
                counts["quarantined"] += 1
            elif word == record["first"]:
                counts["agree"] += 1
            else:
                counts["review"] += 1
                print(record["id"], word, record["first"])
    print(dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "compare"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    {"prepare": prepare, "compare": compare}[args.action](args.directory)
