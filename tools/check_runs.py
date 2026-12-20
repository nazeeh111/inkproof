"""Validate a detailed InkProof run receipt using only the standard library."""

from __future__ import annotations

import argparse
import json
import sys
from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path

COMMON = {
    "schema",
    "size",
    "runs",
    "budget",
    "levels",
    "sha256",
    "source",
    "status",
    "observations",
    "capacity",
    "ink_count",
    "paper_count",
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _pair(value):
    _require(
        type(value) is list and len(value) == 2 and all(type(v) is int for v in value),
        "Expected a pair of integers",
    )
    return value


def _source(receipt, crop, size):
    encoded = receipt["source"]
    _require(
        type(encoded) is str and len(encoded) == 4 * ((size + 2) // 3),
        "Wrong source length",
    )
    raw = b64decode(encoded, validate=True)
    _require(len(raw) == size and b64encode(raw).decode("ascii") == encoded, "Invalid source")
    _require(sha256(raw).hexdigest() == receipt["sha256"], "Wrong crop digest")
    _require(crop is None or raw == crop, "Receipt differs from supplied crop")
    return raw


def _pattern(witness, raw, width, dark, paper):
    """Check an actual occupancy assignment against all certain pixels."""
    _require(type(witness) is dict and witness.keys() == {"spans", "distance"}, "Bad witness")
    spans = witness["spans"]
    _require(type(spans) is list and len(spans) <= (width + 1) // 2, "Bad run list")
    occupied = [False] * width
    prior = -1
    for span in spans:
        start, end = _pair(span)
        _require(prior < start < end <= width, "Unordered, adjacent or invalid spans")
        occupied[start:end] = [True] * (end - start)
        prior = end
    cost = 0
    for x, on in enumerate(occupied):
        column = raw[x::width]
        if on:
            cost += all(v >= paper for v in column)
        else:
            cost += sum(v <= dark for v in column)
    stated = witness["distance"]
    _require(type(stated) is int and stated == cost, "Wrong full-source distance")
    return len(spans), cost


def _selection(receipt, raw, width, height, dark, paper, bound, need):
    capacity = receipt["capacity"]
    _require(type(capacity) is int and 1 <= capacity <= need, "Invalid capacity")
    _require(bound or capacity == need, "One run needs only ink")
    ink, barriers = receipt["ink"], receipt["barriers"]
    _require(type(ink) is list and type(barriers) is list, "Missing observation lists")
    positive = need + bound * capacity
    negative = positive - capacity
    _require(len(ink) == positive and len(barriers) == negative, "Wrong disclosure sizes")
    counts = {
        "ink_count": positive,
        "paper_count": negative,
        "observations": positive + height * negative,
    }
    for key, count in counts.items():
        _require(type(receipt[key]) is int and receipt[key] == count, f"Wrong {key}")

    scores = [0] * width
    seen = set()
    for point in ink:
        x, y = _pair(point)
        _require(0 <= x < width and 0 <= y < height, "Ink outside crop")
        index = y * width + x
        _require(index not in seen and raw[index] <= dark, "Repeated or uncertain ink")
        seen.add(index)
        scores[x] += 1
    for x in barriers:
        _require(type(x) is int and 0 <= x < width, "Invalid barrier")
        _require(scores[x] == 0 and all(v >= paper for v in raw[x::width]), "Invalid paper")
        scores[x] = -1

    # Any occupied interval can save at most capacity disagreements
    # compared with leaving all its columns empty.
    ending = 0
    for score in scores:
        ending = max(0, ending + score)
        _require(ending <= capacity, "An interval saves too many disagreements")

    if bound:
        count, cost = _pattern(receipt["lower_bound"], raw, width, dark, paper)
        # Among count runs (or the internal gaps), the cheapest count-bound
        # deletions (or bridges) must cost at least need-cost disagreements.
        _require(count > bound, "Too few runs in the lower bound witness")
        _require(cost + (count - bound) * (capacity - 1) < need, "Weak lower bound")


def verify(receipt, crop: bytes | None = None) -> dict:
    """Verify sufficiency and minimum size, or an explicit counterexample.

    With no crop argument, the embedded bytes define the source.
    Supply independently obtained row-major gray8 bytes to bind the crop.
    """
    _require(type(receipt) is dict and COMMON <= receipt.keys(), "Incomplete receipt")
    _require(receipt["schema"] == "inkproof.runs/1", "Wrong receipt schema")
    width, height = _pair(receipt["size"])
    _require(width > 0 and height > 0 and width * height <= 32768, "Invalid crop dimensions")
    dark, paper = _pair(receipt["levels"])
    _require(0 <= dark < paper <= 255, "Invalid thresholds")
    runs, budget = receipt["runs"], receipt["budget"]
    _require(type(runs) is int and runs > 0, "Invalid run count")
    _require(type(budget) is int and budget >= 0, "Invalid budget")
    raw = _source(receipt, crop, width * height)

    if receipt["status"] == "insufficient":
        _require(receipt.keys() == COMMON | {"counterexample"}, "Wrong failure fields")
        for field in ("observations", "capacity", "ink_count", "paper_count"):
            _require(receipt[field] is None, "Unexpected size claim")
        count, cost = _pattern(receipt["counterexample"], raw, width, dark, paper)
        _require(count < runs and cost <= budget, "Invalid counterexample")
    else:
        _require(receipt["status"] == "forced", "Unknown status")
        extra = {"ink", "barriers"}
        if runs > 1:
            extra.add("lower_bound")
        _require(receipt.keys() == COMMON | extra, "Wrong success fields")
        _selection(receipt, raw, width, height, dark, paper, runs - 1, budget + 1)
    return dict(valid=True, status=receipt["status"], observations=receipt["observations"])


def _object(items):
    obj = dict(items)
    _require(len(obj) == len(items), "Duplicate JSON key")
    return obj


def _read(path, limit):
    if path == Path("-"):
        data = sys.stdin.buffer.read(limit + 1)
    else:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    _require(len(data) <= limit, "Input too large")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, help="Receipt JSON file or - for stdin")
    parser.add_argument("--crop", type=Path, help="Original row-major gray8 crop bytes")
    args = parser.parse_args()
    try:
        document = json.loads(_read(args.receipt, 8 * 1024 * 1024), object_pairs_hook=_object)
        crop = _read(args.crop, 32768) if args.crop else None
        print(json.dumps(verify(document, crop)))
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f"Invalid receipt: {error}\n")


if __name__ == "__main__":
    main()
