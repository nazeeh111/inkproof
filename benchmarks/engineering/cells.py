"""Geometry only. Numeric values play no role in this process."""

from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    from .regions import BLOCKS
except ImportError:
    from regions import BLOCKS


def pgid(page):
    if page < 40:
        return f"tn2474-{page - 2}"
    if page < 100:
        return f"wsp679a-{page - 12}"
    return f"wsp887-{page - 8}"


def field(page, row, column):
    return f"{pgid(page)}-r{row:02}c{column:02}"


def runs(vector, minimum):
    v = np.flatnonzero(vector >= minimum)
    if not len(v):
        return []
    return [
        (int(k[0]), int(k[-1] + 1))
        for k in np.split(v, np.flatnonzero(np.diff(v) > 1) + 1)
    ]


def cells(page, image):
    mask = np.asarray(image) < 128
    offset = 0
    tables = []
    for block, (top, bottom, n, ranges) in enumerate(BLOCKS[page]):
        table = []
        for ci, (left, right) in enumerate(ranges):
            rows = [
                (a + top, b + top)
                for a, b in runs(mask[top:bottom, left:right].sum(1), 2)
                if b - a > 6
            ]
            if (page, block, ci) == (67, 0, 1):
                assert rows[2] == (1452, 1516)
                rows[2:3] = [(1452, 1483), (1485, 1516)]
            if (page, block, ci) == (67, 1, 0):
                rows.append(None)
            if (page, block, ci) == (38, 0, 2):
                rows.append(None)
            if (page, block, ci) == (38, 3, 0):
                rows.insert(0, None)
            assert len(rows) >= n, (page, block, ci, len(rows))
            for ri, span in enumerate(rows[:n]):
                if span is None:
                    continue
                start, end = span
                # Include the edge pixels of narrow strokes and descenders.
                if start > top and mask[start - 1, left:right].any():
                    start -= 1
                if end < bottom and mask[end, left:right].any():
                    end += 1
                xs = np.flatnonzero(mask[start:end, left:right].any(0))
                x0, x1 = left + int(xs[0]), left + int(xs[-1]) + 1
                box = [x0, start, x1, end]
                table.append(
                    {
                        "id": field(page, offset + ri + 1, ci + 1),
                        "box": box,
                        "row": offset + ri + 1,
                        "column": ci + 1,
                    }
                )
        offset += n
        tables.append(sorted(table, key=lambda i: (i["row"], i["column"])))
    return [item for table in tables for item in table]


def sheets(pairs, path):
    # A deterministic permutation independent of any transcription.
    path = Path(path)
    path.mkdir(exist_ok=True)
    pairs = sorted(
        pairs, key=lambda p: sha256(("blind-2026-12-17-v1/" + p[0]).encode()).digest()
    )
    font = ImageFont.load_default(19)
    mapping = {}
    for start in range(0, len(pairs), 60):
        subset = pairs[start : start + 60]
        canvas = Image.new("L", (5 * 330, ((len(subset) + 4) // 5) * 113), 239)
        draw = ImageDraw.Draw(canvas)
        name = f"blind{start // 60 + 1:02}"
        for j, (key, crop) in enumerate(subset):
            x = (j % 5) * 330
            y = (j // 5) * 113
            draw.rectangle((x + 1, y + 1, x + 328, y + 111), fill=255)
            draw.text((x + 5, y + 5), str(j + 1), font=font, fill=110)
            w, h = crop.size
            factor = min(3.8, 276 / w, 90 / h)
            thumb = crop.resize(
                (round(w * factor), round(h * factor)),
                resample=Image.Resampling.LANCZOS,
            )
            canvas.paste(
                thumb,
                (x + 42 + (277 - thumb.width) // 2, y + (112 - thumb.height) // 2),
            )
            mapping[key] = (name, j + 1)
        canvas.save(path / (name + ".png"))
    return mapping
