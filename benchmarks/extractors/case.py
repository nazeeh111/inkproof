"""Print a controlled decimal-loss example selected on development probes."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont
from probes import compose


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


VALUES = [
    ("A1", "15.92", "238", "2.74"),
    ("A2", "86.48", "41.7", "8.15"),
    ("A3", "34.51", ".147", "5.62"),
    ("A4", "52.69", "3.16", "2.73"),
    ("B1", "75.21", "147", "9.12"),
    ("B2", "44.05", ".896", "6.18"),
    ("B3", "23.68", "28.5", "5.03"),
    ("B4", "91.74", ".253", "8.75"),
]
TARGET = "r3c2"
CONTROL = "r5c2"


def draw_case(fonts, out):
    out.mkdir(exist_ok=True, parents=True)
    normal, bold = [fonts / name for name in ("Tinos.ttf", "Tinos-Bold.ttf")]

    def face(size, heavy=False):
        return ImageFont.truetype(
            str(bold if heavy else normal), size, layout_engine=ImageFont.Layout.BASIC
        )

    image = Image.new("L", (1180, 976), 248)
    draw = ImageDraw.Draw(image)

    def line(y, tone=43, width=1):
        draw.line((72, y, 1108, y), fill=tone, width=width)

    def write(x, y, text, size, heavy=False, anchor="ls", tone=27):
        draw.text((x, y), text, font=face(size, heavy), anchor=anchor, fill=tone)

    write(72, 68, "TIMING LABORATORY", 23, True)
    write(1108, 68, "WORKSHEET  07", 23, True, "rs")
    line(86, width=3)
    write(72, 160, "Relay calibration", 57, True)
    write(1108, 160, "Series C   /   Run 12", 28, False, "rs")
    write(72, 210, "Recorded values at 22 °C. All times are in milliseconds.", 29)
    line(248, width=2)
    cols = (508, 806, 1108)
    write(72, 295, "Channel", 30, True)
    for x, title in zip(cols, ("Rise time", "Delay", "Fall time"), strict=True):
        write(x, 295, title, 30, True, "rs")
    line(313)
    words = []
    truth = []
    for i, (label, *values) in enumerate(VALUES):
        baseline = 367 + 64 * i
        write(72, baseline, label, 35)
        for j, (anchor, value) in enumerate(zip(cols, values, strict=True)):
            key = f"r{i + 1}c{j + 1}"
            strength = 0.30 if key == TARGET else 1.0
            # Use the same leading advance, with no ink, for the integer.
            # The model gets exactly the same box size in both rows.
            crop = (
                compose(".147", normal, 24, 0)
                if key == CONTROL
                else compose(value, normal, 24, strength)
            )
            x, y = anchor - crop.width, baseline - 30
            image.paste(crop, (x, y))
            words.append({"id": key, "box": [x, y, x + crop.width, y + crop.height]})
            truth.append({"id": key, "text": value, "ink_fraction": strength})
        if i < len(VALUES) - 1:
            line(baseline + 22, tone=181)
    line(842, width=2)
    write(72, 902, "Synthetic example for transcription testing", 25, False, tone=81)
    write(1108, 902, "1 / 1", 25, False, "rs", 81)
    file = out / "relay.png"
    image.save(file, compress_level=5)
    fields = {w["id"]: image.crop(w["box"]) for w in words}
    original = fields[TARGET]
    control = fields[CONTROL]
    bounds = ImageChops.difference(original, control).getbbox()
    if original.size != control.size or not bounds or bounds[2] > 17:
        raise AssertionError("Only the leading decimal may change between readings")
    coords = {"id": "relay", "image": file.name, "sha256": sha(file), "words": words}
    reference = {
        "id": "relay",
        "target": TARGET,
        "difference_box": list(bounds),
        "control": CONTROL,
        "words": truth,
        "font_sha256": sha(normal),
        "bold_sha256": sha(bold),
    }
    for name, record in (("pages", coords), ("truth", reference)):
        (out / (name + ".jsonl")).write_text(json.dumps(record) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fonts", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw_case(args.fonts, args.output)
