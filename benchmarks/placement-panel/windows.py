"""Find shared aperture options using only page registration and blank margins."""

import json
from collections import Counter
from pathlib import Path

import numpy as np

from fetch import digest, require
from geometry import bounds, unpack

HEIGHTS = (26, 28, 24, 30, 22, 32, 20)
EXTRA = 7


def guards(clear, first, direction):
    """Allow a two-pixel antialias fringe, then stop at the next nonblank line."""
    inner = first
    for _ in range(3):
        if clear[inner]:
            break
        inner += direction
    else:
        return None
    outer = inner
    while 0 < outer < len(clear) - 1 and clear[outer + direction]:
        outer += direction
    return inner, outer


def separated(plain, split):
    """A vertical boundary may not divide any eight-connected ink component."""
    left = plain[:, split - 1]
    right = plain[:, split]
    return (
        np.all(left | right)
        and np.all(left[1:] | right[:-1])
        and np.all(left[:-1] | right[1:])
    )


def split_guard(raw, split):
    plain = raw == 255
    require(separated(plain, split), "connected glyphs across split")
    if np.all(plain[:, split - 1]) or np.all(plain[:, split]):
        return "blank column"
    return "disconnected ink"


def windows(r):
    chip, (ox, oy) = unpack(r)
    x0, y0, x1, y1 = bounds(r["native"])
    a, b = r["native"]
    plain = chip == 255
    clean_rows = plain[:, x0 - ox : x1 - ox].all(axis=1)
    top = guards(clean_rows, y0 - oy - 1, -1)
    bottom = guards(clean_rows, y1 - oy, 1)
    if not top or not bottom:
        return
    mids = sorted(range(a[2], b[0] + 1), key=lambda x: (abs(2 * x - a[2] - b[0]), x))
    for h in HEIGHTS:
        # Two blank rows inside each vertical edge, one more beyond each edge.
        first = max(top[1] + 1, bottom[0] + 2 - h)
        last = min(top[0] - 1, bottom[1] - h)
        if first > last:
            continue
        center = (a[1] + a[3] - h) // 2 - oy
        start = max(first, min(center, last))
        cols = plain[start - 1 : start + h + 1].all(axis=0)
        left = guards(cols, x0 - ox - 1, -1)
        right = guards(cols, x1 - ox, 1)
        if not left or not right:
            continue
        for x in mids:
            split = x - ox
            if not separated(plain[start : start + h], split):
                continue
            lo = split - left[0] - 1
            hi = min(lo + EXTRA, split - left[1] - 1)
            ro = right[0] - split
            ri = min(ro + EXTRA, right[1] - split)
            if lo > hi or ro > ri or min(lo, ro) < 1 or max(lo, ro) > 63:
                continue
            local = plain[start : start + h, split - lo : split + ro]
            if not (np.all(local[:2]) and np.all(local[-2:])):
                continue
            good = True
            for reg, startx, endx in [(a, split - lo, split), (b, split, split + ro)]:
                xx, yy, u, v = reg
                ys, xs = np.nonzero(~plain[start : start + h, startx:endx])
                if (
                    not len(ys)
                    or xs.min() + startx < xx - ox - 2
                    or xs.max() + startx >= u - ox + 2
                    or ys.min() + start < yy - oy - 2
                    or ys.max() + start >= v - oy + 2
                ):
                    good = False
                    break
            if good:
                yield [h, x, start + oy, lo, min(hi, 63), ro, min(ri, 63)]


def image_part(row, choice):
    chip, (ox, oy) = unpack(row)
    x0, y0, x1, y1 = choice
    raw = chip[y0 - oy : y1 - oy, x0 - ox : x1 - ox]
    require(raw.shape == (y1 - y0, x1 - x0), "crop exceeds chip")
    return raw


def trim_hash(raw):
    yy, xx = np.nonzero(raw != 255)
    require(len(xx) > 0, "empty crop")
    core = raw[yy.min() : yy.max() + 1, xx.min() : xx.max() + 1]
    return digest(str(core.shape).encode() + core.tobytes())


def main():
    counts = Counter()
    out = []
    with Path("tmp/geometry.jsonl").open() as source:
        for line in source:
            r = json.loads(line)
            if "reject" in r:
                counts[r["reject"]] += 1
                continue
            options = list(windows(r))
            if not options:
                counts["no common-band view"] += 1
                continue
            h, x, y, l, _, right, _ = options[0]
            core = trim_hash(image_part(r, [x - l, y, x + right, y + h]))
            counts["registered " + r["position"]] += 1
            r.pop("tile")
            out.append(r | {"views": options, "core": core})
    Path("tmp/views.json").write_text(json.dumps(out))
    print(counts)


if __name__ == "__main__":
    main()
