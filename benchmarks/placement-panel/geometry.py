"""Register PDFium's glyph bounds against Poppler's unchanged page render."""

import base64
import ctypes
import json
import math
import subprocess
import zlib
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import numpy as np
import pypdfium2 as pdf

from anchor import normchar
from fetch import ROOT, digest, require

DPI = 150
MARGIN = 32


def raster_pages(path, doc, numbers):
    """Read whole PGM pages from one Poppler process per short contiguous run."""
    groups = []
    for n in sorted(numbers):
        if groups and n == groups[-1][-1] + 1 and len(groups[-1]) < 6:
            groups[-1].append(n)
        else:
            groups.append([n])
    for group in groups:
        cmd = [
            "pdftoppm",
            "-f",
            str(group[0]),
            "-l",
            str(group[-1]),
            "-gray",
            "-r",
            str(DPI),
            "-cropbox",
            str(path),
        ]
        process = subprocess.run(cmd, capture_output=True, check=True, timeout=450)
        raw = process.stdout
        start = 0
        for pn in group:
            page = doc[pn - 1]
            require(
                page.get_rotation() == 0 and page.get_bbox()[:2] == (0.0, 0.0),
                (path, pn),
            )
            require(page.get_bbox() == page.get_cropbox(), (path, pn))
            w, h = (math.ceil(x * DPI / 72) for x in page.get_size())
            header = f"P5\n{w} {h}\n255\n".encode()
            require(
                raw.startswith(header, start),
                ("PGM page dimensions", path, pn, raw[start : start + 24]),
            )
            start += len(header)
            pixels = np.frombuffer(
                raw, dtype=np.uint8, count=w * h, offset=start
            ).reshape(h, w)
            start += w * h
            yield pn, page, pixels
            page.close()
        require(len(raw) == start, ("PGM length", path))


def bounds(rects):
    return [
        min(r[0] for r in rects),
        min(r[1] for r in rects),
        max(r[2] for r in rects),
        max(r[3] for r in rects),
    ]


def box_px(rect, h):
    x0, y0, x1, y1 = rect
    s = DPI / 72
    return [
        math.floor(x0 * s),
        math.floor((h - y1) * s),
        math.ceil(x1 * s),
        math.ceil((h - y0) * s),
    ]


def font(tp, index):
    buf = ctypes.create_string_buffer(500)
    flags = ctypes.c_int()
    n = pdf.raw.FPDFText_GetFontInfo(tp, index, buf, len(buf), ctypes.byref(flags))
    require(n <= len(buf), "font name too long")
    return buf.value.decode("utf8", "replace")


def info(row, tp, h):
    indices = row["indices"]
    chars = [chr(pdf.raw.FPDFText_GetUnicode(tp, i)) for i in indices]
    require(
        "".join(map(normchar, chars)) == row["base"] + row["operand"],
        "character mismatch",
    )
    if any(abs(pdf.raw.FPDFText_GetCharAngle(tp, i)) > 1e-5 for i in indices):
        return "rotated"
    rects = [tp.get_charbox(i) for i in indices]
    if any(r <= l or t <= b for l, b, r, t in rects):
        return "missing glyph rectangle"
    boxes = [box_px(rect, h) for rect in rects]
    n = len(row["base"])
    base, operand = bounds(boxes[:n]), bounds(boxes[n:])
    if base[2] > operand[0]:
        return "overlapping horizontal bounds"
    if any(q[0] < p[0] or q[0] - p[2] > 7 for p, q in pairwise(boxes)):
        return "not adjacent on line"
    x0, y0, x1, y1 = bounds([base, operand])
    if x1 - x0 > 92 or y1 - y0 > 42:
        return "nonlocal"
    return {
        "native": [base, operand],
        "char_bounds": [[round(x, 6) for x in rect] for rect in rects],
        "pdf_text": "".join(chars),
        "fonts": [font(tp, i) for i in indices],
    }


def locate(rows):
    docs = defaultdict(lambda: defaultdict(list))
    for r in rows:
        docs[r["pdf"]][r["page"]].append(r)
    for name, pages in sorted(docs.items()):
        print(name, len(pages), "pages", flush=True)
        path = ROOT / name
        doc = pdf.PdfDocument(path)
        for pn, page, pixels in raster_pages(path, doc, pages):
            candidates = pages[pn]
            tp = page.get_textpage()
            page_hash = digest(pixels.tobytes())
            for r in candidates:
                meta = info(r, tp, page.get_height())
                if isinstance(meta, str):
                    yield {"uid": r["uid"], "reject": meta}
                    continue
                x0, y0, x1, y1 = bounds(meta["native"])
                m = MARGIN
                tile = pixels[y0 - m : y1 + m, x0 - m : x1 + m]
                if tile.shape != (y1 - y0 + 2 * m, x1 - x0 + 2 * m):
                    yield {"uid": r["uid"], "reject": "page edge"}
                    continue
                packed = base64.b64encode(
                    zlib.compress(tile.tobytes(), level=2)
                ).decode()
                yield r | meta | {"tile": packed, "page_pixels": page_hash}
            tp.close()
        doc.close()


def unpack(row):
    x0, y0, x1, y1 = bounds(row["native"])
    m = MARGIN
    data = zlib.decompress(base64.b64decode(row["tile"]))
    tile = np.frombuffer(data, dtype=np.uint8).reshape(y1 - y0 + 2 * m, x1 - x0 + 2 * m)
    return tile, (x0 - m, y0 - m)


def main():
    anchors = json.loads(Path("tmp/anchors.json").read_bytes())
    counts = Counter()
    dest = Path("tmp/geometry.jsonl")
    old = set()
    if dest.exists():
        source = {r["uid"]: r for r in anchors}
        with dest.open() as f:
            for line in f:
                r = json.loads(line)
                uid = r["uid"]
                require(uid in source and uid not in old, "stale geometry")
                if "reject" not in r:
                    require(
                        all(r[k] == v for k, v in source[uid].items()),
                        "candidate changed",
                    )
                    unpack(r)
                counts[r.get("reject", "ok")] += 1
                old.add(uid)
    with dest.open("a") as f:
        for r in locate(a for a in anchors if a["uid"] not in old):
            counts[r.get("reject", "ok")] += 1
            f.write(json.dumps(r) + "\n")
    print(counts)


if __name__ == "__main__":
    main()
