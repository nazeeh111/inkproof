"""Test horizontal crop boundaries using only a grayscale context.

No digit count, recognized string, model, or external page coordinates
enter the decision. Every distance conditions on the crop and cutoffs.
A high score requests inspection. It does not establish that a mark is
a digit, or that any adjacent ink belongs to the field.
"""

from __future__ import annotations

from hashlib import sha256

VERSION = "inkproof.aperture/1"


def _levels(pixels, width, box):
    """Two order statistics on the submitted field alone, rounded half up."""
    x, _, r, h = box
    hist = [0] * 256
    for y in range(h):
        for v in pixels[y * width + x : y * width + r]:
            hist[v] += 1

    def percentile(p):
        rank = (((r - x) * h - 1) * p + 50) // 100
        for i, count in enumerate(hist):
            if rank < count:
                return i
            rank -= count
        raise ValueError("Invalid raster")

    black = percentile(3)
    span = percentile(80) - black
    if span < 32:
        return None
    return [black + 9 * span // 20, black + 13 * span // 20 + 1]


def _policy(h):
    return {
        "radius": h // 2,
        "gap_width": (h + 5) // 6,
        "stripe_width": (h + 19) // 20,
        "stripe_rows": (9 * h + 9) // 10,
        "body_rows": (h + 1) // 2,
        "shared_rows": (h + 3) // 4,
    }


def _edge(rows, cut, p):
    """Rows are cropped to [cut - radius, cut + radius). 0 paper, 1 ink, 2 free."""
    h = len(rows)
    r, g, s = p["radius"], p["gap_width"], p["stripe_width"]
    origin = cut - r
    columns = [0] * (2 * r)
    support = [0] * (2 * r - s + 1)
    whole, shared = [], []
    for y, row in enumerate(rows):
        left, right = row.count(1, 0, r), row.count(1, r)
        whole.append((left + right, y, 0, 2 * r))
        shared.append((left, y, 0, r) if left <= right else (right, y, r, 2 * r))
        last = -1
        for x, v in enumerate(row):
            if v:
                last = x
            if v == 1:
                columns[x] += 1
            # At this stripe's right endpoint, does the row contain possible ink?
            start = x - s + 1
            if 0 <= start <= last:
                support[start] += 1

    prefix = [0]
    for num in columns:
        prefix.append(prefix[-1] + num)
    gap, start = min((prefix[i + g] - prefix[i], i) for i in range(r - g, r + 1))
    stripe = support.index(max(support))
    keep = {
        "sparse": sorted(whole)[: h - p["body_rows"] + 1],
        "unaligned": sorted(shared)[: h - p["shared_rows"] + 1],
    }
    costs = {
        "gap": gap,
        "rule": max(0, p["stripe_rows"] - support[stripe]),
        **{name: sum(t[0] for t in seq) for name, seq in keep.items()},
    }
    closest = min(costs, key=costs.get)
    price = costs[closest]
    if closest == "rule":
        changes = [
            [origin + stripe, y] for y, row in enumerate(rows) if not any(row[stripe : stripe + s])
        ][:price]
    else:
        if closest == "gap":
            regions = [(0, y, start, start + g) for y in range(h)]
        else:
            regions = keep[closest]
        changes = [
            [origin + x, y] for _, y, lo, hi in regions for x in range(lo, hi) if rows[y][x] == 1
        ]
    if len(changes) != price:
        raise RuntimeError("Inconsistent witness")
    return {
        "cut": cut,
        "band": [origin, 0, cut + r, h],
        "gap": [origin + start, origin + start + g],
        "stripe": [origin + stripe, origin + stripe + s],
        "costs": costs,
        "distance": price,
        "closest": closest,
        "free_as_ink": closest == "rule",
        "flips": changes,
    }


def _buffer(gray, width):
    try:
        buf = memoryview(gray)
    except TypeError as exc:
        raise ValueError("Use a 2-D uint8 buffer or flat bytes") from exc
    if buf.format != "B" or buf.ndim not in (1, 2):
        raise ValueError("Use unsigned 8-bit grayscale samples")
    if buf.ndim == 2:
        if width is not None:
            raise ValueError("Width is already defined by the array")
        h, width = buf.shape
    else:
        if type(width) is not int or width < 1 or buf.nbytes % width:
            raise ValueError("Supply a positive width dividing the byte count")
        h = buf.nbytes // width
    if not (1 <= h <= 512 and 1 <= width <= 4096):
        raise ValueError("Use a nonempty context up to 4096 by 512 pixels")
    return buf.tobytes(), width, h


def aperture_test(gray, inner, *, width=None, levels=None, allowance=None):
    """Assess the two sides of an unscaled, horizontally expanded field.

    Pass a 2-D uint8 buffer, or flat grayscale bytes with an explicit width.
    The original field occupies a half-open [x0, 0, x1, H] rectangle relative
    to this context. Each side needs floor(H/2) pixels on both sides of the
    cut. Missing sides are withheld. Pass [ink_max, paper_min] for fixed
    cutoffs, otherwise infer them on the original field. The default pixel
    allowance is floor(H/10).

    If either tested side exceeds the allowance, inspect the wider image.
    No signal is an abstention, never approval of a transcription. Top-level
    distance is the larger side distance, not a joint edit distance.
    """
    pixels, width, h = _buffer(gray, width)
    if not (
        isinstance(inner, (tuple, list))
        and len(inner) == 4
        and all(type(z) is int for z in inner)
        and 0 <= inner[0] < inner[2] <= width
        and inner[1] == 0
        and inner[3] == h
    ):
        raise ValueError("Use [left, 0, right, height] inside the context")
    if allowance is None:
        allowance = h // 10
    if type(allowance) is not int or allowance < 0:
        raise ValueError("Use a nonnegative integer allowance")
    if levels is None:
        levels = _levels(pixels, width, inner)
    elif (
        not isinstance(levels, (tuple, list))
        or len(levels) != 2
        or any(type(z) is not int for z in levels)
        or not 0 <= levels[0] < levels[1] <= 255
    ):
        raise ValueError("Use [ink_max, paper_min] with 0 <= ink_max < paper_min <= 255")
    policy = _policy(h)
    out = {
        "schema": VERSION,
        "size": [width, h],
        "sha256": sha256(pixels).hexdigest(),
        "inner": list(inner),
        "levels": None if levels is None else list(levels),
        "policy": policy,
        "allowance": allowance,
        "edges": {"left": None, "right": None},
        "distance": None,
        "status": "insufficient",
        "reason": "missing_context",
    }
    if h < 8 or inner[2] - inner[0] < policy["radius"]:
        out["reason"] = "small_field"
        return out
    if levels is None:
        out["reason"] = "low_contrast"
        return out
    lut = bytes(1 if v <= levels[0] else 0 if v >= levels[1] else 2 for v in range(256))
    radius = policy["radius"]
    distances = []
    for side, cut in (("left", inner[0]), ("right", inner[2])):
        if radius <= cut <= width - radius:
            rows = [
                pixels[i + cut - radius : i + cut + radius].translate(lut)
                for i in range(0, len(pixels), width)
            ]
            result = _edge(rows, cut, policy)
            out["edges"][side] = result
            distances.append(result["distance"])
    if distances:
        out["distance"] = max(distances)
        if out["distance"] > allowance:
            out.update(status="inspect", reason="boundary_conflict")
        elif len(distances) == 2:
            out.update(status="no_signal", reason="alternative_possible")
    return out
