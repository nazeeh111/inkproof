"""Check the minimum erasure proof for an impression, using only standard Python.

The check is conditional on the encoded rasters and exposure model. To bind
the aperture to an independent source, pass the raw, row-major grayscale crop.
"""

import argparse
import json
from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path

FACES = ("Tinos", "Arimo", "Tinos-Bold", "Cousine", "IBMPlexSans", "IBMPlexMono", "SourceSerif4")
PROBES = ("nominal", "right", "left", "down", "up", "blur")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decode(s, n):
    require(isinstance(s, str) and len(s) == ((n + 2) // 3) * 4, "Size mismatch")
    raw = b64decode(s, validate=True)
    require(len(raw) == n and b64encode(raw).decode() == s, "Invalid plane")
    return raw


def views(box, w, h):
    def sample(x, y):
        return box[x + y * w] if 0 <= x < w and 0 <= y < h else 0

    def pixel(index):
        y, x = divmod(index, w)
        v = box[index]
        axial = tuple(
            round((v + sample(x + dx, y + dy)) / 2) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
        )
        kernel = (49, 158, 49)
        blur = sum(
            kernel[i] * kernel[j] * sample(x + i - 1, y + j - 1) for i in range(3) for j in range(3)
        )
        return v, *axial, (blur + 32768) // 65536

    return zip(*(pixel(i) for i in range(w * h)), strict=True)


def _check(proof, crop):
    require(proof["schema"] == "inkproof.mark/1", "Unknown format")
    require(proof["glyph"] in (".", "·", ",", "-", "+"), "Invalid glyph")
    box = proof["box"]
    require(
        isinstance(box, list) and len(box) == 4 and all(type(k) is int and k >= 0 for k in box),
        "Invalid box",
    )
    x, y, r, b = box
    w, h = r - x, b - y
    require(4 <= min(w, h) <= max(w, h) <= 66, "Dimensions")
    require(proof["mark_box"] == [x + 1, y + 1, r - 1, b - 1], "Incorrect halo")
    src = decode(proof["source"], w * h)
    require(sha256(src).hexdigest() == proof["source_sha256"], "Source digest")
    if crop is not None:
        require(src == crop, "External source differs")
    ink = [255 - i for i in src]
    edge = {i for i in range(w * h) if i % w in (0, w - 1) or i // w in (0, h - 1)}
    require(all(ink[i] == 0 for i in edge) and max(ink) > 0, "Not isolated")
    maximum = min(1020, 5 * max(ink))
    require(proof["exposure_times_four"] == [2 * max(ink), maximum], "Exposure mismatch")
    stamps = proof["stamps"]
    require(isinstance(stamps, list) and len(stamps) == len(FACES), "Lost faces")
    require([t["face"] for t in stamps] == list(FACES), "Wrong faces")
    require(proof["vertices"] == len(FACES) * len(PROBES), "Wrong probe count")
    minimum = w * h + 1
    witness = proof["reversal"]
    linked = False
    for item in stamps:
        base = decode(item["ink"], w * h)
        require(all(base[i] == 0 for i in edge), "Unexpected border in stamp")
        for name, t in zip(PROBES, views(base, w, h), strict=True):
            # Independent direct expansion of the two scaled squared losses.
            delta = sum(
                (1020 * p) ** 2 - (1020 * p - maximum * z) ** 2 for p, z in zip(ink, t, strict=True)
            )
            start = delta // maximum
            lower = start
            n = 0
            for cap in sorted((2040 * p * z for p, z in zip(ink, t, strict=True)), reverse=True):
                if lower <= 0:
                    break
                lower -= cap
                n += 1
            require(lower <= 0, "No adverse completion")
            minimum = min(minimum, n)
            if (witness["face"], witness["probe"]) != (item["face"], name):
                continue
            linked = True
            edits = witness["erase"]
            require(isinstance(edits, list) and len(edits) == n, "Wrong attack size")
            positions = set()
            for pair in edits:
                require(
                    isinstance(pair, list) and len(pair) == 2 and all(type(i) is int for i in pair),
                    "Bad position",
                )
                px, py = pair
                require(x <= px < r and y <= py < b, "Edit outside frame")
                positions.add((px - x) + (py - y) * w)
            after = start - sum(2040 * ink[i] * t[i] for i in positions)
            require(
                len(positions) == n
                and after <= 0
                and after == witness["after"]
                and start == witness["before"],
                "Ineffective reversal",
            )
    require(linked and len(witness["erase"]) == minimum, "Nonminimal reversal")
    require(
        type(proof["minimum_erased"]) is int and proof["minimum_erased"] == minimum, "Wrong minimum"
    )
    require(proof["all_prefer_ink"] is (minimum > 0), "Wrong decision")
    return dict(
        minimum_erased=minimum, all_prefer_ink=minimum > 0, box=box, external_crop=crop is not None
    )


def check(proof, *, crop=None):
    try:
        return _check(proof, crop)
    except (KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Malformed certificate") from exc


def _unique(items):
    data = dict(items)
    require(len(items) == len(data), "Duplicate key")
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("proof", type=Path)
    ap.add_argument(
        "--crop", type=Path, help="Raw observed gray bytes including the one-pixel margin"
    )
    args = ap.parse_args()
    require(args.proof.stat().st_size <= 1024 * 1024, "Certificate too large")
    if args.crop:
        require(args.crop.stat().st_size <= 66**2, "Crop too large")
    try:
        proof = json.loads(args.proof.read_bytes(), object_pairs_hook=_unique)
        print(json.dumps(check(proof, crop=args.crop.read_bytes() if args.crop else None)))
    except (ValueError, RecursionError) as exc:
        ap.error(str(exc))
