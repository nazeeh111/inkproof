"""Locate text-layer targets in 216 dpi PDFium pages and record native boxes."""

import base64
import json
import math
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pypdfium2 as pdf

from anchor import glyph, letter
from fetch import ROOT


def bounds(rects):
    return [
        min(r[0] for r in rects),
        min(r[1] for r in rects),
        max(r[2] for r in rects),
        max(r[3] for r in rects),
    ]


def rect_px(rect, width, height):
    rw, rh = math.ceil(width * 3), math.ceil(height * 3)
    left, b, r, t = rect
    return [
        math.floor(left * rw / width),
        math.floor((height - t) * rh / height),
        math.ceil(r * rw / width),
        math.ceil((height - b) * rh / height),
    ]


def info(r, tp, w, h):
    chars = [glyph(tp, i) for i in r["indices"]]
    if [letter(c) for c in chars] != list(r["base"] + r["operand"]):
        raise ValueError(r.get("id", r.get("uid")))
    if len(set(r["indices"])) != len(chars):
        return "ligature"
    pdfrects = [tp.get_charbox(idx) for idx in r["indices"]]
    if any(x1 <= x0 or y1 <= y0 for x0, y0, x1, y1 in pdfrects):
        return "missing rectangle"
    n = len(r["base"])
    px = [rect_px(rect, w, h) for rect in pdfrects]
    base, operand = bounds(px[:n]), bounds(px[n:])
    if base[2] > operand[0]:
        return "intersecting x bounds"
    if any(p[2] > q[0] + 1 for p, q in zip(px, px[1:], strict=False)):
        return "nonseparable glyphs"
    return dict(
        native=[base, operand],
        char_bounds=[[round(x, 6) for x in a] for a in pdfrects],
        pdf_text="".join(chars),
    )


def locate(anchors):
    pages = defaultdict(lambda: defaultdict(list))
    for r in anchors:
        pages[r["pdf"]][r["page"]].append(r)
    for path, by_page in pages.items():
        doc = pdf.PdfDocument(ROOT / path)
        print("register", path, len(by_page), flush=True)
        for pn, rows in sorted(by_page.items()):
            page = doc[pn - 1]
            w, h = page.get_size()
            tp = page.get_textpage()
            bitmap = page.render(scale=3, grayscale=True)
            raster = bitmap.to_numpy().reshape(bitmap.height, bitmap.width)
            for r in rows:
                meta = info(r, tp, w, h)
                if isinstance(meta, str):
                    yield dict(uid=r["uid"], reject=meta)
                    continue
                x0, y0, x1, y1 = bounds(meta["native"])
                if x1 - x0 > 126 or y1 - y0 > 90:
                    yield dict(uid=r["uid"], reject="not local")
                    continue
                margin = 32
                chip = raster[y0 - margin : y1 + margin, x0 - margin : x1 + margin]
                if chip.shape != (y1 - y0 + 2 * margin, x1 - x0 + 2 * margin):
                    yield dict(uid=r["uid"], reject="page boundary")
                    continue
                packed = base64.b64encode(zlib.compress(chip.tobytes())).decode()
                yield r | meta | dict(tile=packed, margin=margin)
            bitmap.close()
            tp.close()
            page.close()
        doc.close()


def unpack(r):
    m = r["margin"]
    x0, y0, x1, y1 = bounds(r["native"])
    data = zlib.decompress(base64.b64decode(r["tile"]))
    a = np.frombuffer(data, dtype=np.uint8).reshape(y1 - y0 + 2 * m, x1 - x0 + 2 * m)
    return a, (x0 - m, y0 - m)


if __name__ == "__main__":
    anchors = json.loads(Path("tmp/anchors.json").read_text())
    records = list(locate(anchors))
    Path("tmp/geometry.json").write_text(json.dumps(records))
    print(Counter(r.get("reject", "OK") for r in records))
