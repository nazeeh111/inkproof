"""Development-only challenge sweep. Ground truth never enters the OCR adapter."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SAMPLES = (
    "-237.48",
    "-19.65",
    "-6240",
    "-0.04",
    "+31.77",
    "+810",
    "459.27",
    "7.03",
    "62.84",
    "0.125",
    "173.6",
    ".147",
    "15,640",
    "7,800",
    "23,954",
    "971,203",
    "624,968",
    "105,820",
)
FONTS = ("Tinos", "IBMPlexMono", "Arimo", "SourceSerif4")
CAPS = (16, 24)
STRENGTH = (1.0, 0.65, 0.45, 0.30, 0.20)


def compose(text, font_path, cap, strength, background=248, dark=27):
    # Use the prefix advances for placement. Reduce only punctuation ink by
    # a declared amount, retaining the digits and original spacing.
    ss = 4
    font = ImageFont.truetype(str(font_path), 128, layout_engine=ImageFont.Layout.BASIC)
    y = font.getbbox("0")
    font = font.font_variant(size=round(ss * 128 * cap / (y[3] - y[1])))
    pad = round(0.24 * cap)
    left, top, right, bottom = font.getbbox(text)
    width = math.ceil((right - left) / ss) + 2 * pad
    height = math.ceil((bottom - top) / ss) + 2 * pad
    page = Image.new("L", (width * ss, height * ss), background)
    draw = ImageDraw.Draw(page)
    for i, char in enumerate(text):
        amount = strength if char in "+-., " else 1
        color = round(background + (dark - background) * amount)
        x = pad * ss - left + font.getlength(text[:i])
        draw.text((x, pad * ss - top), char, fill=color, font=font)
    return page.resize((width, height), Image.Resampling.LANCZOS).filter(
        ImageFilter.GaussianBlur(0.45)
    )


def sweep(fonts, dest):
    dest.mkdir(exist_ok=True)
    truth = []
    manifest = []
    for family in FONTS:
        for size in CAPS:
            image = Image.new("L", (5 * 230, len(SAMPLES) * 56), 248)
            rows = []
            gt = []
            for row, value in enumerate(SAMPLES):
                for col, strength in enumerate(STRENGTH):
                    field = f"r{row + 1}c{col + 1}"
                    crop = compose(value, fonts / (family + ".ttf"), size, strength)
                    x, y = 230 * (col + 1) - crop.width - 20, row * 56 + 6
                    assert x >= 230 * col and crop.height <= 50
                    image.paste(crop, (x, y))
                    rows.append({"id": field, "box": [x, y, x + crop.width, y + crop.height]})
                    gt.append({"id": field, "text": value, "strength": strength})
            key = f"signs-{family}-{size}"
            image.save(dest / (key + ".png"))
            sha = hashlib.sha256((dest / (key + ".png")).read_bytes()).hexdigest()
            truth.append({"id": key, "words": gt})
            manifest.append({"id": key, "sha256": sha, "image": key + ".png", "words": rows})
    for name, rows in [("truth", truth), ("pages", manifest)]:
        (dest / (name + ".jsonl")).write_text("".join(json.dumps(row) + "\n" for row in rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fonts", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    sweep(args.fonts, args.out)
