"""Locate the chosen grid cells using hand-recorded landmarks and whitespace."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MONTHS = [f"{1898 + i}-{2 * (i + 1):02d}" for i in range(6)]

# A few lines of the printed grid survive very close to the last numeral.
# The keys are (month, day, hour), coordinates are half-open source pixels.
RIGHT_EDGES = {
    ("1900-06", 27, 2): 261,
    ("1900-06", 29, 6): 638,
    ("1902-10", 11, 23): 2245,
    ("1902-10", 16, 16): 1588,
}


def interpolate(a, b, i):
    """Nearest pixel on one of ten lines between the end landmarks."""
    return ((9 - i) * a + i * b + 4) // 9


def locate(pages):
    marks = json.loads((HERE / "landmarks.json").read_bytes())
    for i, month in enumerate(MONTHS):
        name = "fw-" + month
        page = pages[name]
        stamp = marks[month]

        # The mask serves only to find cell margins. Every crop uses page pixels.
        mask = page.point([int(level < 105) for level in range(256)])
        positions = {}
        for c in range(10):
            hour = 1 + 14 * (i // 3) + c
            centers, spans = [], []
            for r in range(10):
                first = interpolate(stamp["x_top"][c], stamp["x_bottom"][c], r)
                last = interpolate(stamp["x_top"][c + 1], stamp["x_bottom"][c + 1], r)
                x = first + 4
                end = last - (6 if hour == 24 else 2)
                spans.append((x, end))
                anchor = interpolate(stamp["y_left"][r], stamp["y_right"][r], c)
                band = mask.crop((x + 6, anchor - 16, end - 5, anchor + 17))
                width, rows = band.width, band.tobytes()
                dark = [
                    anchor - 16 + j
                    for j in range(33)
                    if rows[width * j : width * (j + 1)].count(1) >= 3
                ]
                centers.append((dark[0] + dark[-1] + 1) // 2)
            for r, y in enumerate(centers):
                day = 1 + 10 * (i % 3) + r
                top, bottom = y - 16, y + 17
                if r:
                    top = max(top, (centers[r - 1] + y + 1) // 2)
                if r < 9:
                    bottom = min(bottom, (centers[r + 1] + y + 1) // 2)
                # A blot in the row beneath a narrow gap runs above its type.
                if (month, hour) == ("1902-10", 18):
                    if day == 17:
                        bottom = 954
                    if day == 18:
                        top = 954
                left, right = spans[r]
                left = margin(mask, left + 2, top, bottom, 1)
                right = margin(mask, right, top, bottom, -1)
                right = RIGHT_EDGES.get((month, day, hour), right)
                positions[r, c] = {
                    "page": name,
                    "row": day,
                    "column": hour,
                    "box": [left, top, right, bottom],
                }
        for key in sorted(positions):
            yield positions[key]


def margin(mask, nominal, top, bottom, direction):
    """Find the least ink in two adjoining columns near a vertical divider."""
    strip = mask.crop((nominal - 5, top, nominal + 5, bottom)).tobytes()
    counts = [strip[i::10].count(1) for i in range(10)]

    def gaps(cut):
        edge = cut + 5 if direction > 0 else cut + 4
        return counts[edge], counts[edge + direction], abs(cut)

    return nominal + min(range(-3, 4), key=gaps)
