"""Enumerate clean, unmodified rectangular views using margins around source boxes."""

import json
from pathlib import Path

import numpy as np

from geometry import bounds, unpack


def dimensions(clean, idx, step):
    # The first blank guard may be just beyond a glyph's antialias fringe.
    guard = idx
    for _ in range(3):
        if clean[guard]:
            break
        guard += step
    else:
        return None
    far = guard
    while 0 < far < len(clean) - 1 and clean[far + step]:
        far += step
    return sorted([guard - step, far - step])


def windows(row):
    # All measurements serve to register unaltered source crops. No position
    # claim or numeric cutoffs from a verifier enter the margin calculation.
    tile, (ox, oy) = unpack(row)
    x0, y0, x1, y1 = bounds(row["native"])
    a, b = row["native"]
    bg = int(np.bincount(tile.ravel()).argmax())
    if bg == 0:
        return
    plain = tile == bg
    rows = np.all(plain[:, x0 - ox : x1 - ox], axis=1)
    top = dimensions(rows, y0 - oy - 1, -1)
    bottom = dimensions(rows, y1 - oy, 1)
    if not top or not bottom:
        return
    miny, maxy = top[0], top[1]
    low, high = bottom[0] + 1, bottom[1] + 1
    minheight = low - maxy
    h0 = minheight + (4 - minheight) % 4
    mids = sorted(range(a[2], b[0] + 1), key=lambda x: (abs(2 * x - a[2] - b[0]), x))
    for h in range(h0, min(h0 + 24, high - miny + 1), 4):
        first = max(miny, low - h)
        last = min(maxy, high - h)
        if first > last:
            continue
        # Center the base if feasible without losing the operand or crossing
        # other lines. Prefer blank vertical padding on both sides.
        ybase = (a[1] + a[3] - h) // 2 - oy
        pad = int(first < last and h >= minheight + 2)
        y = max(first, min(last, ybase))
        y = max(min(last, low - h + pad), min(y, max(first, maxy - pad)))
        cols = np.all(plain[y - 1 : y + h + 1], axis=0)
        left = dimensions(cols, x0 - ox - 1, -1)
        right = dimensions(cols, x1 - ox, 1)
        if not left or not right:
            continue
        for x in mids:
            pos = x - ox
            if not (cols[pos - 1] or cols[pos]):
                continue
            yield (
                h,
                x,
                y + oy,
                pos - left[1],
                pos - left[0],
                right[0] + 1 - pos,
                right[1] + 1 - pos,
            )


def main():
    source = json.loads(Path("tmp/geometry.json").read_text())
    result = []
    for r in source:
        if "reject" in r:
            continue
        dims = list(windows(r))
        if dims:
            result.append(
                {k: v for k, v in r.items() if k not in ("tile", "margin")} | dict(views=dims)
            )
    Path("tmp/views.json").write_text(json.dumps(result))
    print("Registrations with a clean view", len(result))


if __name__ == "__main__":
    main()
