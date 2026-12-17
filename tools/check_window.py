"""Check a sufficient InkProof window with Python's standard library.

This checks a strict preference for a supplied pair and shared convex blends
of six views. It cannot establish minimum area, text, or authenticity.
"""

import argparse
import json
import re
from base64 import b64decode, b64encode
from hashlib import sha256
from itertools import combinations_with_replacement
from pathlib import Path

FIELDS = set(
    "schema box window labels templates paper pixels crop_sha256 witness_source_sha256 "
    "tolerance preference lower_bounds rounding".split()
)
PAIRS = tuple(combinations_with_replacement(range(6), 2))


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _array(value, length, kind):
    return type(value) is list and len(value) == length and all(type(x) is kind for x in value)


def _decode(text, size):
    _require(type(text) is str and len(text) == 4 * ((size + 2) // 3), "Wrong plane length")
    data = b64decode(text, validate=True)
    _require(len(data) == size and b64encode(data).decode("ascii") == text, "Invalid plane")
    return data


def _views(data, w, h, paper, rounding):
    def half(total):
        lower, remainder = divmod(total, 2)
        return lower + int(remainder and (rounding == "half_up" or lower % 2))

    # Reflect across the centers of the border pixels for the blur only.
    # Singleton axes repeat the sole sample. Round once after both passes.
    horizontal = []
    for i, v in enumerate(data):
        col = i % w
        left = i - 1 if col else i + int(w > 1)
        right = i + 1 if col < w - 1 else i - int(w > 1)
        horizontal.append(49 * (data[left] + data[right]) + 158 * v)
    for i, v in enumerate(data):
        row, col = divmod(i, w)
        up = i - w if row else i + (w if h > 1 else 0)
        down = i + w if row < h - 1 else i - (w if h > 1 else 0)
        blur = 49 * (horizontal[up] + horizontal[down]) + 158 * horizontal[i]
        yield (
            v,
            half(v + (data[i - 1] if col else paper)),
            half(v + (data[i + 1] if col < w - 1 else paper)),
            half(v + (data[i - w] if row else paper)),
            half(v + (data[i + w] if row < h - 1 else paper)),
            (blur + 32768) // 65536,
        )


def check(receipt):
    """Return a checked preference and gap, or raise ValueError."""
    _require(type(receipt) is dict and receipt.keys() == FIELDS, "Unexpected receipt fields")
    _require(receipt["schema"] == "inkproof.window/1", "Unknown schema")
    box, window = receipt["box"], receipt["window"]
    _require(_array(box, 4, int) and _array(window, 4, int), "Expected integer coordinates")
    x0, y0, x1, y1 = box
    left, top, right, bottom = window
    _require(0 <= x0 <= left < right <= x1 and 0 <= y0 <= top < bottom <= y1, "Invalid rectangle")
    w, h = x1 - x0, y1 - y0
    _require(max(w, h) <= 512 and w * h <= 16384, "Frame too large")
    _require(_array(receipt["labels"], 2, str), "Expected two labels")
    _require(_array(receipt["templates"], 2, str), "Expected two templates")
    rounding = receipt["rounding"]
    _require(rounding in ("half_even", "half_up"), "Invalid shift rounding")
    paper, tol, sign = receipt["paper"], receipt["tolerance"], receipt["preference"]
    _require(all(type(n) is int and 0 <= n <= 255 for n in (paper, tol)), "Invalid gray level")
    _require(type(sign) is int and sign in (-1, 1), "Invalid preference")
    _require(_array(receipt["lower_bounds"], len(PAIRS), int), "Expected 21 integer bounds")
    pixels = _decode(receipt["pixels"], (right - left) * (bottom - top))
    digest = sha256(pixels).hexdigest()
    _require(digest == receipt["crop_sha256"], "Crop digest mismatch")
    link = receipt["witness_source_sha256"]
    _require(type(link) is str and re.fullmatch("[0-9a-f]{64}", link), "Invalid source digest")
    _require(window != box or digest == link, "Full source digest mismatch")

    views = [_views(_decode(s, w * h), w, h, paper, rounding) for s in receipt["templates"]]
    bounds = [0] * len(PAIRS)
    patch = iter(pixels)
    for i, (a, b) in enumerate(zip(*views, strict=True)):
        row, col = divmod(i, w)
        lo, hi = 0, 255
        if left <= x0 + col < right and top <= y0 + row < bottom:
            v = next(patch)
            lo, hi = max(0, v - tol), min(255, v + tol)
        for index, (j, k) in enumerate(PAIRS):
            # The x² terms cancel. Each pixel can independently take the
            # endpoint minimizing this coefficient of the shared blend.
            slope = sign * (b[j] + b[k] - a[j] - a[k])
            intercept = sign * (a[j] * a[k] - b[j] * b[k])
            bounds[index] += intercept + slope * (lo if slope >= 0 else hi)
    _require(bounds == receipt["lower_bounds"], "Incorrect lower bounds")
    _require(min(bounds) > 0, "Strict preference not established")
    return {"window": window, "preference": sign, "minimum_gap": min(bounds)}


def _bind(receipt, witness):
    """Check witness planes only. Witnesses omit paper and shift rounding."""
    _require(type(witness) is dict and witness.get("schema") == "inkproof.witness/1", "Bad witness")
    box, planes = witness.get("box"), witness.get("planes")
    _require(_array(box, 4, int) and box == receipt["box"], "Witness box mismatch")
    _require(witness.get("labels") == receipt["labels"], "Witness labels mismatch")
    _require(_array(planes, 3, str) and planes[1:] == receipt["templates"], "Template mismatch")
    x0, y0, x1, y1 = box
    w = x1 - x0
    source = _decode(planes[0], w * (y1 - y0))
    _require(
        sha256(source).hexdigest()
        == witness.get("source_sha256")
        == receipt["witness_source_sha256"],
        "Witness source digest mismatch",
    )
    left, top, right, bottom = receipt["window"]
    crop = b"".join(
        source[row * w + left - x0 : row * w + right - x0] for row in range(top - y0, bottom - y0)
    )
    _require(b64encode(crop).decode("ascii") == receipt["pixels"], "Witness crop mismatch")


def _read(path):
    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs), "Duplicate JSON key")
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("--witness", type=Path, help="Also bind the crop to a full witness JSON")
    args = parser.parse_args()
    try:
        receipt = _read(args.certificate)
        result = check(receipt)
        if args.witness:
            _bind(receipt, _read(args.witness))
        print(json.dumps(result))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
