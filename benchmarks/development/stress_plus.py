"""Separate stress control, using bundled fonts as observed sources."""

import json
import math
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from inkproof.raster import FACES, font
from inkproof.segments import segment

try:
    from inkproof.segments import plus_shape
except ImportError:
    from plus_shape import plus_shape

cv2.setNumThreads(1)


def sample(face, cap, text, position):
    f = font(face, 128)
    box = f.getbbox("0")
    f = f.font_variant(size=round(4 * 128 * cap / (box[3] - box[1])))
    x, y, r, b = f.getbbox(text)
    pad = 16
    w, h = math.ceil((r - x + 2 * pad) / 4), math.ceil((b - y + 2 * pad) / 4)
    im = Image.new("L", (4 * w, 4 * h), color=240)
    ImageDraw.Draw(im).text((pad - x + position, pad - y + (3 - position)), text, font=f, fill=23)
    return np.array(
        im.resize((w, h), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(0.5))
    )


out = {}
records = []
for face in FACES:
    stats = Counter()
    for cap in [11, 14, 17, 20, 24, 32]:
        for offset in [0, 1, 2, 3]:
            for text in ["+46", "460", "9+80", "44.4"]:
                strip = segment(sample(face, cap, text, offset))
                stats["fields"] += 1
                if len(strip.marks) != len(text):
                    stats["unaligned"] += 1
                    continue
                for mark, truth in zip(strip.marks, text, strict=True):
                    left, t, right, b = mark.rect
                    patch = strip.ink[t:b, left:right]
                    old = mark.kind == "+"
                    new = mark.kind in ("digit", "+") and plus_shape(patch, strip.height)
                    stats["positions"] += 1
                    stats["true_positive_marks"] += truth == "+"
                    stats["old_missed"] += truth == "+" and not old
                    stats["new_missed"] += truth == "+" and not new
                    stats["old_false"] += truth != "+" and old
                    stats["new_false"] += truth != "+" and new
                    if (truth == "+") != new or (truth == "+") != old:
                        records.append(
                            dict(
                                face=face,
                                cap=cap,
                                text=text,
                                truth=truth,
                                new=new,
                                old=old,
                                height=mark.height / strip.height,
                                aspect=mark.aspect,
                            )
                        )
    out[face] = dict(stats)
    print(face, stats, flush=True)
Path("stress_plus.json").write_text(json.dumps(dict(summary=out, mismatch=records), indent=2))
