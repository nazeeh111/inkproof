#!/usr/bin/env python3
"""Check a complete InkProof shared-exposure certificate using only the standard library.

Keep check_positions.py beside this file. Use --crop to match row-major gray8
bytes and --tonal-band to require the percentile-based band. Digit count, style,
drift and budget are assumptions. Page provenance is outside this check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from bisect import bisect_right
from pathlib import Path

if __package__:
    from . import check_positions as p
else:
    # Isolated mode (-I) omits the script's own directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_positions as p

require = p.require


def tonal_band(raw):
    """Compute nearest-rank 2nd and 90th percentiles by sorting the original bytes."""
    ordered = sorted(raw)
    low = ordered[(len(ordered) - 1) // 50]
    spread = ordered[(9 * len(ordered) - 1) // 10] - low
    if spread < 36:
        return None
    return [low + 2 * spread // 5, low + 33 * spread // 50]


def lower_bounds(record, raw, area):
    """Check the supplied partition directly, without replaying the producer's search.

    For q inside [l, r], certain ink at l is certain at q, and certain paper
    at r is certain at q. Every mask therefore costs at least as much at q
    as in this relaxation. Take the smallest verified bound over the cover
    for each slot. An attaining mask at a single q then proves optimality.
    """
    low, high = record["thresholds"]
    g, digits = record["drift"], record["digits"]
    # Both certain sets change monotonically, so their sizes identify classes.
    ordered = sorted(raw)
    starts = set()
    last = None
    for q in range(low, high + 1):
        counts = bisect_right(ordered, q - g), bisect_right(ordered, q + g)
        if counts != last:
            starts.add(q)
            last = counts
    require(record["level_classes"] == len(starts), "incorrect number of threshold classes")
    cover = record["cover"]
    require(type(cover) is list and 1 <= len(cover) <= len(starts), "invalid cover size")
    require(record["interval_solves"] == 2 * len(cover) - 1, "inconsistent binary tree size")
    verified = []
    cursor = low
    for item in cover:
        require(p.array(item, 3), "invalid interval")
        left, right, bounds = item
        require(left == cursor and p.integer(right, left, high), "gap, overlap or bad endpoint")
        require(left in starts, "interval splits a threshold class")
        levels = [left - g, right + g + 1]
        actual = p.distances(raw, record["size"][0], levels, area, digits)
        require(bounds == actual, f"wrong lower bounds on [{left}, {right}]")
        verified.append(actual)
        cursor = right + 1
    require(cursor == high + 1, "incomplete threshold cover")
    return [
        min((v for v in column if v is not None), default=None)
        for column in zip(*verified, strict=True)
    ]


def check(record, crop=None, *, require_tonal_band=False):
    """Return the certified distances in slot order from -1. Raise ValueError on mismatch."""
    p.strict_types(record)
    require(type(record) is dict and record.get("schema") == "inkproof.exposure/1", "bad schema")
    names = (
        "schema size source sha256 digits levels style budget status position compatible "
        "reason trials drift thresholds"
    )
    if record.get("reason") != "short":
        names += " zones uncertain cover interval_solves level_classes"
        if "separation" in record:
            names += " separation"
    if "origin" in record:
        names += " origin"
    require(record.get("levels") is not None, "cannot check exposure without fixed levels")
    p.fields(record, names, "receipt")
    require(p.array(record["size"], 2), "bad dimensions")
    width, height = record["size"]
    require(
        p.integer(width, 1, 512) and p.integer(height, 1, 160) and width * height <= 32768,
        "bad size",
    )
    if "origin" in record:
        p.check_origin(record["origin"], width, height)
    raw = p.binary(record["source"], width * height, "source")
    require(hashlib.sha256(raw).hexdigest() == record["sha256"], "source digest mismatch")
    require(crop is None or raw == crop, "crop bytes differ")
    levels, g = record["levels"], record["drift"]
    require(p.array(levels, 2) and all(p.integer(v, 0, 255) for v in levels), "invalid levels")
    if require_tonal_band:
        require(levels == tonal_band(raw), "levels differ from tonal band")
    require(p.integer(g, 0, 127), "invalid drift")
    a, b = levels
    low, high = a + g, b - 1 - g
    require(low <= high and record["thresholds"] == [low, high], "invalid threshold domain")
    digits, budget, style = record["digits"], record["budget"], record["style"]
    require(p.integer(digits, 1, 20) and p.integer(budget, 0, 32768), "invalid digits or budget")
    require(style in ("raised", "baseline"), "invalid style")

    # Geometry is fixed by the original band, even in narrower subintervals.
    area = p.zones(raw, width, a, style)
    if area is None:
        require(record["reason"] == "short" and record["status"] == "abstain", "short extent")
        require(
            record["position"] is None and record["trials"] == record["compatible"] == [],
            "short receipt must contain no trials or position",
        )
        return []
    require(record.get("zones") == area, "incorrect zones")
    require(record["uncertain"] == sum(a < pixel < b for pixel in raw), "wrong uncertainty count")
    require(p.array(record["trials"], digits + 1), "missing or extra trial")
    require((high - low + 1) * width**2 * (height + digits) <= 300_000_000, "outside v1 size limit")
    free = p.distances(raw, width, levels, area, digits)
    lower = lower_bounds(record, raw, area)
    compatible = []
    for i, trial in enumerate(record["trials"]):
        slot = i - 1
        names = "position free_distance threshold distance spans"
        p.fields(trial, names if free[i] is None else names + " mask", f"slot {slot}")
        require(
            trial["position"] == slot and trial["free_distance"] == free[i],
            f"wrong position or free distance for slot {slot}",
        )
        q = trial["threshold"]
        require(trial["distance"] == lower[i], f"cover fails to prove distance for slot {slot}")
        if free[i] is None:
            require(q is None and lower[i] is None and trial["spans"] == [], "impossible slot")
            continue
        require(p.integer(q, low, high), f"invalid shared threshold for slot {slot}")
        require(lower[i] is not None and lower[i] >= free[i], "inconsistent relaxation")
        # One q applies to every pixel of this mask, including the blank margins.
        p.check_mask(trial, raw, width, [q - g, q + g + 1], area, digits)
        if lower[i] <= budget:
            compatible.append(slot)

    position = compatible[0] if len(compatible) == 1 else None
    status = "unique" if position is not None else "abstain"
    reason = (
        "only_compatible_position"
        if position is not None
        else ("ambiguous" if compatible else "outside_model")
    )
    require(record["compatible"] == compatible, "wrong compatible set")
    require(record["status"] == status and record["position"] == position, "wrong decision")
    require(record["reason"] == reason, "wrong reason")
    if "separation" in record:
        p.check_separation(record["separation"], raw, width, levels, area, digits, budget, position)
    return lower


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--crop", type=Path, help="independent row-major gray8 crop")
    parser.add_argument(
        "--tonal-band", action="store_true", help="verify the percentile-based levels"
    )
    args = parser.parse_args()
    try:
        record = json.loads(
            args.receipt.read_text(encoding="utf-8"), object_pairs_hook=p.unique_fields
        )
        crop = args.crop.read_bytes() if args.crop else None
        minima = check(record, crop, require_tonal_band=args.tonal_band)
    except (OSError, RecursionError, ValueError) as exc:
        parser.exit(1, f"Invalid certificate: {exc}\n")
    print(
        json.dumps(
            {
                "status": record["status"],
                "position": record["position"],
                "compatible": record["compatible"],
                "distances": minima,
                "thresholds": record["thresholds"],
                "drift": record["drift"],
                "witness_thresholds": [t["threshold"] for t in record["trials"]],
                "intervals": len(record.get("cover", [])),
                "crop_matched": crop is not None,
                "tonal_band_checked": args.tonal_band,
            }
        )
    )


if __name__ == "__main__":
    main()
