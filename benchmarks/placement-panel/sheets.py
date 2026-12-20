"""Produce private visual registration sheets. The stimuli themselves stay unchanged."""

import json
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

from fetch import ROOT
from geometry import unpack

W, H = 546, 169
N = 21


def shorten(text):
    return " ".join(text.replace("−", "-").replace(" ", " ").split())


def sheets(rows):
    original = defaultdict(dict)
    for r in rows:
        original[r["source"]][r["paragraph"]] = None
    for name, paras in original.items():
        for i, p in enumerate(ET.parse(ROOT / name).find("body").iter("p"), 1):
            if i in paras:
                paras[i] = "".join(p.itertext())
    active = {r["uid"] for r in rows}
    raw = {}
    with Path("tmp/geometry.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            if r["uid"] in active:
                raw[r["uid"]] = r
    folder = Path("tmp/pdfs")
    folder.mkdir(exist_ok=True, parents=True)
    try:
        font = ImageFont.truetype("Arial.ttf", size=13)
        mini = ImageFont.truetype("Arial.ttf", size=12)
    except OSError:
        font = ImageFont.load_default(size=13)
        mini = ImageFont.load_default(size=12)
    for index, r in enumerate(rows):
        if index % N == 0:
            page = Image.new("RGB", (W * 3, H * (N // 3)), "#f4f6f8")
            d = ImageDraw.Draw(page)
        x = (index % 3) * W
        y = (index % N // 3) * H
        uid = r["uid"]
        text = original[r["source"]][r["paragraph"]]
        a, b, c = r["start"], r["split_at"], r["end"]
        context = (
            f"{text[max(0, a - 24) : a]}[{text[a:b]}|{text[b:c]}]{text[c : c + 26]}"
        )
        title = f"{index + 1:03}  {r['position']}   {r['base']} | {r['operand']}     {r['kind']}   {r['document']}  p{r['page']}  #{uid[:8]}"
        d.text((x + 6, y + 3), title, font=font, fill="#0e2032")
        d.text((x + 6, y + 21), shorten(context)[:72], font=mini, fill="#136049")
        tile, (ox, oy) = unpack(raw[uid])
        x0, y0, x1, y1 = r["crop"]
        left, top, right, bottom = x0 - ox, y0 - oy, x1 - ox, y1 - oy
        src = Image.fromarray(tile)
        clip = src.crop((left, top, right, bottom))
        surrounding = src.convert("RGB")
        guide = ImageDraw.Draw(surrounding)
        guide.rectangle((left - 1, top - 1, right, bottom), outline="#D57312")
        surround = surrounding.crop(
            (
                0,
                max(0, top - 13),
                surrounding.width,
                min(bottom + 14, surrounding.height),
            )
        )
        scale = min(3, 285 / surround.width, 120 / surround.height)
        surround = surround.resize(
            (int(surround.width * scale), int(surround.height * scale)),
            Image.Resampling.NEAREST,
        )
        page.paste(surround, (x + 6, y + 40))
        scale = min(4, 228 / clip.width, 109 / clip.height)
        pane = clip.resize(
            (int(clip.width * scale), int(clip.height * scale)),
            Image.Resampling.NEAREST,
        )
        page.paste(pane, (x + 302, y + 45))
        split = x + 302 + round(r["split"] * pane.width / clip.width)
        for yy in (y + 39, y + 46 + pane.height):
            d.line((split, yy, split, yy + 4), fill="#a2332d", width=2)
        d.line((x, y + H - 1, x + W, y + H - 1), fill="#b4c3cd")
        if (index + 1) % N == 0 or index + 1 == len(rows):
            path = folder / f"review-{index // N + 1:02}.png"
            page.save(path)
            print(path)


if __name__ == "__main__":
    sheets(json.loads(Path("tmp/chosen.json").read_bytes()))
