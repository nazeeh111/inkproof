"""Internal visual QA sheets. The original crop stays untouched."""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from fetch import ROOT
from geometry import unpack

out = Path("tmp/pdfs")
out.mkdir(parents=True, exist_ok=True)
selected = json.loads(Path("tmp/chosen.json").read_text())
want = {r["uid"] for r in selected}
source = {
    r["uid"]: r for r in json.loads(Path("tmp/geometry.json").read_text()) if r["uid"] in want
}
cache = {(r["source"]): (ROOT / r["source"]).read_text() for r in selected}
views = {}
duplicates = {}
W, H = 550, 155
N = 27
f = ImageFont.load_default(size=14)
small = ImageFont.load_default(size=12)


def safe(s):
    return s.replace("−", "-").replace("×", "x").encode("latin-1", "replace").decode("latin-1")


for k, r in enumerate(selected):
    if k % N == 0:
        sheet = Image.new("RGB", (W * 3, H * (N // 3)), (242, 245, 249))
        d = ImageDraw.Draw(sheet)
    idx = k % N
    x = idx % 3 * W
    y = idx // 3 * H
    uid = r["uid"]
    tile, (ox, oy) = unpack(source[uid])
    x0, y0, x1, y1 = r["crop"]
    a, b, c, e = x0 - ox, y0 - oy, x1 - ox, y1 - oy
    clip = Image.fromarray(tile[b:e, a:c])
    checksum = hashlib.sha256(clip.tobytes()).hexdigest()
    if checksum in views:
        print("identical", k + 1, views[checksum] + 1, r["position"], r["arm"])
        duplicates[k + 1] = views[checksum] + 1
    views[checksum] = k
    title = f"{k + 1:3}  {r['position']}  {r['base']} / {r['operand']}    {r['document'][-8:]} p{r['page']}   {Path(r['source']).stem}:{r['line']}"
    d.text((x + 6, y + 2), title, font=f, fill="#162638")
    t = cache[r["source"]]
    start, end = r["start"], r["end"]
    excerpt = t[start - 27 : start] + "[" + t[start:end] + "]" + t[end : end + 31]
    d.text((x + 6, y + 20), safe(" ".join(excerpt.split()))[:79], font=small, fill="#125446")
    image = Image.fromarray(tile).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((a - 1, b - 1, c, e), outline="#eb6812")
    c1, d1 = max(0, b - 6), min(tile.shape[0], e + 6)
    img = image.crop((0, c1, image.width, d1))
    scale = min(2, 105 / img.height, 285 / img.width)
    img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.NEAREST)
    sheet.paste(img, (x + 6, y + 39))
    scale = min(3, 100 / clip.height, 230 / clip.width)
    pane = clip.resize(
        (int(clip.width * scale), int(clip.height * scale)), Image.Resampling.NEAREST
    )
    sheet.paste(pane, (x + 302, y + 42))
    xx = x + 302 + round(r["split"] * pane.width / clip.width)
    for yy in (y + 37, y + 43 + pane.height):
        d.line((xx, yy, xx, yy + 4), fill="#b3400a", width=2)
    d.line((x, y + H - 2, x + W, y + H - 2), fill="#c7d0db")
    if idx == N - 1 or k == len(selected) - 1:
        sheet.save(out / f"review-{k // N + 1:02}.png")
Path("tmp/duplicates.json").write_text(json.dumps(duplicates))
print(len(selected))
