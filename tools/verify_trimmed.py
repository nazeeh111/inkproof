"""Replay a trimmed midpoint receipt with only the Python standard library."""

from __future__ import annotations

import argparse
import json
import sys
from base64 import b64decode
from hashlib import sha256
from itertools import product
from math import inf


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _ints(values, length):
    return (
        isinstance(values, list) and len(values) == length and all(type(v) is int for v in values)
    )


def _read_inputs(report, crops):
    _require(isinstance(report, dict), "expected an object")
    _require(report.get("schema") == "inkproof.trimmed/1", "wrong schema")
    _require(report.get("axis") == "y", "wrong axis")
    _require(report.get("trim") in ("raw", "budget", "2pct"), "unknown trim")
    k = report.get("budget")
    _require(type(k) is int and 0 <= k <= 4, "invalid budget")
    levels = report.get("levels")
    _require(_ints(levels, 2) and 0 <= levels[0] <= levels[1] <= 254, "invalid levels")
    boxes = report.get("boxes")
    _require(isinstance(boxes, list) and len(boxes) == 2, "missing boxes")
    for box in boxes:
        _require(_ints(box, 4), "invalid coordinates")
        x, y, r, b = box
        _require(0 <= x < r and 0 <= y < b and (b - y) * (r - x) <= 32768, "invalid box")
    a, b = boxes
    _require(a[2] <= b[0] and max(a[3], b[3]) - min(a[1], b[1]) <= 512, "invalid layout")
    if crops is not None:
        _require(isinstance(crops, (list, tuple)) and len(crops) == 2, "supply both raw crops")
    if "crops" in report:
        src = report["crops"]
        _require(isinstance(src, list) and len(src) == 2, "invalid crops")
        _require(all(isinstance(s, str) and len(s) <= 43692 for s in src), "invalid encoding")
        embedded = [b64decode(s, validate=True) for s in src]
        if crops is None:
            crops = embedded
        else:
            _require(list(crops) == embedded, "source mismatch")
    _require(crops is not None, "supply both raw crops")
    for data, (x, y, r, b) in zip(crops, boxes, strict=True):
        _require(isinstance(data, bytes) and len(data) == (b - y) * (r - x), "wrong crop size")
    _require(report.get("hashes") == [sha256(s).hexdigest() for s in crops], "hash mismatch")
    return crops


def _trim(m, rule, k):
    return {"raw": 0, "budget": k, "2pct": (2 * m) // 100}[rule]


def _replay(event, report, crops, *, undefined=False):
    keys = {"threshold", "first", "second"}
    if not undefined:
        keys.add("value")
    _require(isinstance(event, dict) and set(event) == keys, "invalid witness")
    q = event["threshold"]
    lo, hi = report["levels"]
    _require(type(q) is int and lo <= q <= hi, "threshold outside range")
    used = 0
    intervals = []
    for mark, data, box in zip(("first", "second"), crops, report["boxes"], strict=True):
        obj = event[mark]
        fields = {"remove", "insert", "ink", "t", "interval"}
        _require(isinstance(obj, dict) and set(obj) == fields, "invalid mark")
        x, y, right, bottom = box
        w = right - x
        bits = [v <= q for v in data]
        seen = set()
        for kind in ("remove", "insert"):
            _require(isinstance(obj[kind], list), "missing edits")
            for point in obj[kind]:
                _require(_ints(point, 2), "invalid edit coordinates")
                col, row = point
                _require(x <= col < right and y <= row < bottom, "edit outside box")
                idx = (row - y) * w + col - x
                _require(idx not in seen and bits[idx] == (kind == "remove"), "invalid edit")
                seen.add(idx)
                bits[idx] = not bits[idx]
                used += 1
                _require(used <= report["budget"], "shared budget exceeded")
        rows = [y + i // w for i, ink in enumerate(bits) if ink]
        m = len(rows)
        t = _trim(m, report["trim"], report["budget"])
        _require(type(obj["ink"]) is int and obj["ink"] == m, "incorrect ink count")
        _require(type(obj["t"]) is int and obj["t"] == t, "incorrect trim count")
        interval = [rows[t], rows[m - 1 - t]] if m > 2 * t else None
        _require(interval is None or _ints(obj["interval"], 2), "invalid endpoints")
        _require(obj["interval"] == interval, "incorrect endpoints")
        intervals.append(interval)
    _require((None in intervals) == undefined, "inconsistent definedness")
    return intervals


def _scenes(crops, levels):
    # Walk every cutoff, skipping only identical pairs of binary crops.
    prev = None
    for q in range(levels[0], levels[1] + 1):
        table = bytes([1]) * (q + 1) + bytes(255 - q)
        pair = tuple(s.translate(table) for s in crops)
        if pair != prev:
            yield pair
            prev = pair


def _options(mask, box, rule, k):
    # Rebuild and sort row lists directly, independently of the SDK's histograms.
    ink, paper = [], []
    for i, bit in enumerate(mask):
        (ink if bit else paper).append(box[1] + i // (box[2] - box[0]))

    def endpoints(start, stop, added, trim):
        # Only the first and last t+1 surviving ink samples can affect the
        # corresponding retained endpoint when the added samples are merged.
        head = ink[start : min(stop, start + trim + 1)]
        tail = ink[max(start, stop - trim - 1) : stop]
        return sorted(head + added)[trim], sorted(tail + added)[-trim - 1]

    for d in range(min(k, len(ink)) + 1):
        for a in range(min(k - d, len(paper)) + 1):
            m = len(ink) - d + a
            t = _trim(m, rule, k)
            _require(m > 2 * t, "a permitted edit leaves too little ink")
            early = endpoints(0, len(ink) - d, paper[:a], t)
            late = endpoints(d, len(ink), paper[len(paper) - a :], t)
            yield d + a, early, late


def _scores(a, b):
    low, high = a
    other = 25 * sum(b)
    return {
        "minus": 34 * low + 16 * high - other - 9,
        "plus": 16 * low + 34 * high - other + 9,
    }


def verify_trimmed(report, *, crops=None):
    """Return True or raise ValueError. Optional crops pin raw row-major source bytes."""
    crops = _read_inputs(report, crops)
    keys = {
        "schema",
        "axis",
        "trim",
        "budget",
        "boxes",
        "levels",
        "hashes",
        "distinct_thresholds",
        "status",
        "position",
    }
    if "crops" in report:
        keys.add("crops")
    undefined = "undefined" in report
    keys.add("undefined" if undefined else "margins")
    if report.get("status") == "abstain":
        keys.add("reason")
    _require(set(report) == keys, "unexpected receipt fields")
    extrema = {"minus": [inf, -inf], "plus": [inf, -inf]}
    n = 0
    k = report["budget"]
    for masks in _scenes(crops, report["levels"]):
        n += 1
        if undefined:
            continue
        options = [
            _options(mask, box, report["trim"], k)
            for mask, box in zip(masks, report["boxes"], strict=True)
        ]
        for (ka, a0, a1), (kb, b0, b1) in product(*options):
            if ka + kb > k:
                continue
            low, high = _scores(a0, b1), _scores(a1, b0)
            for name, bounds in extrema.items():
                bounds[0] = min(bounds[0], low[name])
                bounds[1] = max(bounds[1], high[name])
    count = report["distinct_thresholds"]
    _require(type(count) is int and count == n, "wrong number of distinct thresholds")
    if undefined:
        _replay(report["undefined"], report, crops, undefined=True)
        position, reason = None, "insufficient_ink"
    else:
        margins = report["margins"]
        _require(isinstance(margins, dict) and set(margins) == set(extrema), "missing margins")
        for name, bounds in extrema.items():
            pair = margins[name]
            _require(isinstance(pair, dict) and set(pair) == {"lower", "upper"}, "missing bound")
            for end, expected in zip(("lower", "upper"), bounds, strict=True):
                event = pair[end]
                attained = _scores(*_replay(event, report, crops))[name]
                value = event["value"]
                _require(type(value) is int and value == attained == expected, "incorrect bound")
        position, reason = None, "position_varies"
        if extrema["minus"][0] >= 0:
            position = "super"
        elif extrema["plus"][1] <= 0:
            position = "sub"
        elif extrema["minus"][1] < 0 < extrema["plus"][0]:
            position = "baseline"
    _require(report["position"] == position, "incorrect decision")
    if position is None:
        _require(report["status"] == "abstain" and report["reason"] == reason, "wrong reason")
    else:
        _require(report["status"] == "bounded", "wrong status")
    return True


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "receipt", type=argparse.FileType("r", encoding="utf-8"), nargs="?", default=sys.stdin
    )
    args = parser.parse_args()
    try:
        receipt = json.load(args.receipt, object_pairs_hook=_unique)
        verify_trimmed(receipt)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("Verified", receipt["position"] or receipt["reason"])
