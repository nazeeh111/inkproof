"""Generate randomized, traceable synthetic sheets with fixed text and pixel boxes.

Test fonts are disjoint from development and all fonts in inkproof/assets.
No engine imports or labels from extractors are used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONTS = {
    "dev": ["Barlow-Medium", "Lato", "Lora", "CrimsonText", "Inconsolata"],
    "test": [
        "Bitter",
        "Oswald",
        "WorkSans",
        "LibreBaskerville",
        "SourceCodePro",
        "NotoSans",
        "Vollkorn",
        "EBGaramond",
    ],
}
# Cap height, Gaussian point-spread approximation in pixels, noise, interline drift.
CONDITIONS = {
    "print": (26, 0.23, 1.5, 0.0),
    "fax": (16, 0.51, 8.0, 0.45),
    "micro": (11, 0.68, 11.0, -0.70),
}


def random_number(rng: random.Random):
    length = rng.choice([1, 2, 2, 3, 3, 4, 5, 6])
    value = rng.randint(10 ** (length - 1), 10**length - 1)
    text = f"{value:,}" if length > 3 and rng.random() < 0.28 else str(value)
    if rng.random() < 0.59:
        k = rng.choice([1, 2, 2, 3])
        text += "." + str(rng.randrange(10**k)).zfill(k)
    return rng.choice(("", "", "", "", "", "-", "+")) + text


def sheet(font_path: Path, condition: str, seed: int, columns=5, rows=18):
    """Render using oversampled FreeType and then degrade the entire sheet."""
    rng = random.Random(seed)
    normals = np.random.default_rng(seed)
    cap, blur, noise, drift = CONDITIONS[condition]
    ss = 4
    face = ImageFont.truetype(str(font_path), 128, layout_engine=ImageFont.Layout.BASIC)
    zero = face.getbbox("0")
    face = face.font_variant(size=round(128 * ss * cap / (zero[3] - zero[1])))
    cell_w, cell_h = 14 * cap, round(cap * 2.45)
    width, height = cell_w * columns, cell_h * rows
    sheet = Image.new("L", (width * ss, height * ss), color=248)
    draw = ImageDraw.Draw(sheet)
    words = []
    for row in range(rows):
        for col in range(columns):
            text = random_number(rng)
            x = (col + 1) * cell_w * ss - rng.randint(2 * ss * cap, 3 * ss * cap)
            y = row * cell_h * ss + round(1.64 * ss * cap) + rng.randint(-3, 3)
            p = (x, y)
            tight = draw.textbbox(p, text, font=face, anchor="rs")
            draw.text(p, text, font=face, anchor="rs", fill=rng.randint(9, 46))
            pad = max(3, round(cap * 0.24))
            box = [
                tight[0] // ss - pad,
                tight[1] // ss - pad,
                (tight[2] + ss - 1) // ss + pad,
                (tight[3] + ss - 1) // ss + pad,
            ]
            assert box[0] >= col * cell_w and box[1] >= row * cell_h
            words.append({"id": f"r{row + 1}c{col + 1}", "box": box, "text": text})
    light = np.array(sheet.resize((width, height), Image.Resampling.LANCZOS))
    if drift:
        # Independent deskew residual within each scanline, frozen box padding.
        y, x = np.mgrid[:height, :width].astype(np.float32)
        dy = drift * np.sin(x / (cap * 2.7)) + 0.26 * np.sin(y / (cap * 1.7))
        light = cv2.remap(light, x, y + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    light = cv2.GaussianBlur(light, (5, 5), sigmaX=blur)
    result = light.astype(np.float32) + normals.normal(0, noise, size=light.shape)
    result -= 7 * np.cos(np.arange(width)[None, :] / (cap * 7))
    return Image.fromarray(np.clip(result, 0, 255).astype(np.uint8)), words


def generate(directory: Path, split: str):
    (directory / "images").mkdir(parents=True, exist_ok=True)
    pages = []
    for i, name in enumerate(FONTS[split]):
        path = ROOT / "fonts" / split / (name + ".ttf")
        for j, condition in enumerate(CONDITIONS):
            key = f"synthetic-{name}-{condition}"
            seed = (8310 if split == "dev" else 9473) + 10 * i + j
            image, words = sheet(path, condition, seed)
            file = Path("images") / f"{key}.png"
            image.save(directory / file, compress_level=2)
            pages.append(
                dict(
                    id=key,
                    family=name,
                    image=str(file),
                    source="synthetic",
                    sha256=hashlib.sha256((directory / file).read_bytes()).hexdigest(),
                    split=split,
                    condition=condition,
                    seed=seed,
                    words=words,
                )
            )
    (directory / "pages.jsonl").write_text("".join(json.dumps(p) + "\n" for p in pages))
    print(split, len(pages), "pages,", sum(len(p["words"]) for p in pages), "fields")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=FONTS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    generate(args.out, args.split)
