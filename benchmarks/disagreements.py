"""Prepare two blinded crop orders for a post hoc review of literal disagreements.

The curated references remain the primary labels. These thumbnails show only
pixels already distributed in the corpus and CORD test regions. See the source
notices in both directories. Only the numbered sheets go to a reader.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {"primary": "corpus", "receipts": "receipts"}


def hash_id(tag, case):
    return hashlib.sha256(
        ("blind-check-" + tag + case["page"] + "/" + case["id"]).encode()
    ).digest()


def select():
    selected = []
    for section in SOURCES:
        ledger = (ROOT / "benchmarks/results" / section / "fields.jsonl").read_text()
        rows = [
            row
            for row in map(json.loads, ledger.splitlines())
            if row["track"] == "ppocr" and row["agreed"]
        ]
        investigate = [r for r in rows if r["claim"] != r["truth"] or r["status"] == "flag"]
        pool = [r for r in rows if r["claim"] == r["truth"] and r["status"] != "flag"]
        for row in sorted(investigate, key=lambda r: hash_id("matched", r)):

            def metric(o, row=row):
                def h(b):
                    return b["box"][3] - b["box"][1]

                return (
                    row["family"] != o["family"],
                    abs(len(row["truth"]) - len(o["truth"])),
                    row["page"] != o["page"],
                    abs(h(row) - h(o)),
                    hash_id("matched", o),
                )

            other = min(pool, key=metric)
            pool.remove(other)
            for item, kind in [
                (row, "disagreement" if row["claim"] != row["truth"] else "false_flag"),
                (other, "control"),
            ]:
                selected.append(
                    {
                        "group": section,
                        "selection": kind,
                        **{key: item[key] for key in ("page", "id", "truth", "claim", "box")},
                    }
                )
    return selected


def make(output):
    catalog = {}
    for base in SOURCES.values():
        directory = ROOT / "benchmarks" / base
        for page in map(json.loads, (directory / "pages.jsonl").read_text().splitlines()):
            catalog[page["id"]] = directory / page["image"], page["sha256"]
    rows = select()
    crops = {}
    for case in rows:
        path, sha = catalog[case["page"]]
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError("Changed image")
        with Image.open(path) as im:
            patch = im.crop(case["box"]).convert("L")
        factor = min(6, 286 / patch.width, 102 / patch.height)
        size = (round(patch.width * factor), round(patch.height * factor))
        crops[case["page"], case["id"]] = patch.resize(size, Image.Resampling.NEAREST)
    font = ImageFont.truetype(
        str(ROOT / "src/inkproof/assets/IBMPlexMono.ttf"),
        size=18,
        layout_engine=ImageFont.Layout.BASIC,
    )
    for order in ("a", "b"):
        base = output / order
        base.mkdir(parents=True, exist_ok=True)
        shuffled = sorted(rows, key=lambda r: hash_id(order, r))
        for first in range(0, len(rows), 24):
            sheet = Image.new("L", (4 * 348, 6 * 122), 230)
            draw = ImageDraw.Draw(sheet)
            for i, case in enumerate(shuffled[first : first + 24]):
                x, y = i % 4 * 348, i // 4 * 122
                draw.rectangle((x + 1, y + 1, x + 347, y + 121), fill=255)
                draw.text((x + 6, y + 50), str(first + i + 1), font=font, fill=65)
                im = crops[case["page"], case["id"]]
                sheet.paste(im, (x + 42 + (290 - im.width) // 2, y + (122 - im.height) // 2))
                case[order] = first + i + 1
            sheet.save(base / f"{first // 24 + 1}.png")
    (output / "mapping.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    print("Prepared", len(rows), "crops in two orders")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    make(parser.parse_args().output)
