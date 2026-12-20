"""Smallest observation set forcing a lower bound on occupied-column runs.

The source is ternary after thresholding. Undisclosed and uncertain pixels
are free. This count-only model makes no assumptions about glyph shapes,
row coverage, punctuation, or even the number of digits.
"""

from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from hashlib import sha256

import numpy as np

VERSION = "inkproof.runs/1"


@dataclass(slots=True)
class _Block:
    start: int
    end: int
    weight: int
    left: int
    right: int


def _blocks(columns, need):
    """Coalesce like signs across neutral columns. Keep both ends blank."""
    blocks = []
    for x, value in enumerate([-need, *columns, -need], start=-1):
        if not value:
            continue
        if blocks and (blocks[-1].weight > 0) == (value > 0):
            blocks[-1].end = x + 1
            blocks[-1].weight += value
        else:
            i = len(blocks)
            blocks.append(_Block(x, x + 1, value, i - 1, i + 1))
    return blocks


def _merge(blocks, index):
    """Flip the middle block and absorb its two neighbors in constant time."""
    middle = blocks[index]
    left, right = blocks[middle.left], blocks[middle.right]
    middle.weight += left.weight + right.weight
    middle.start, middle.end = left.start, right.end
    middle.left, middle.right = left.left, right.right
    if middle.left >= 0:
        blocks[middle.left].right = index
    if middle.right < len(blocks):
        blocks[middle.right].left = index
    left.weight = right.weight = 0  # Ignore their stale entries in the buckets.
    return abs(middle.weight)


def _obstruction(columns, bound, need):
    """Return the optimal capacity and its witness, or a full-source rival."""
    if bound == 0:
        ink = sum(max(0, value) for value in columns)
        return (need if ink >= need else None), dict(spans=[], distance=ink)
    paper = columns.count(-1)
    if paper < need:
        return None, dict(spans=[[0, len(columns)]], distance=paper)

    blocks = _blocks(columns, need)
    # An endpoint block contains a sentinel of magnitude need. It never
    # enters a bucket, even after deleting the first or last island.
    buckets = [[] for _ in range(need)]
    for index, block in enumerate(blocks):
        if abs(block.weight) < need:
            buckets[abs(block.weight)].append(index)

    runs = len(blocks) // 2
    distance = 0
    for capacity in range(1, need + 1):
        if runs <= bound or distance + (runs - bound) * capacity >= need:
            break
        # Each merge here increases distance by capacity and removes
        # exactly one run. The stopping expression remains unchanged.
        ready = buckets[capacity]
        while ready and runs > bound:
            index = ready.pop()
            if blocks[index].weight:
                weight = _merge(blocks, index)
                if weight < need:
                    buckets[weight].append(index)
                distance += capacity
                runs -= 1

    spans = [[block.start, block.end] for block in blocks if block.weight > 0]
    return (capacity if runs > bound else None), dict(spans=spans, distance=distance)


def _disclose(dark, columns, capacity, ink_count, paper_count):
    """Retain only effective observations up to the two optimal quotas."""
    free = capacity
    ink, barriers = [], []
    for x, value in enumerate(columns):
        if value < 0:
            if free < capacity and len(barriers) < paper_count:
                barriers.append(x)
                free += 1
        else:
            take = min(value, free, ink_count - len(ink))
            if take:
                ink.extend([x, int(y)] for y in np.flatnonzero(dark[:, x])[:take])
                free -= take
        if len(ink) == ink_count:
            break
    if len(ink) != ink_count or len(barriers) != paper_count or free:
        raise ArithmeticError("The selected observations do not attain both quotas")
    return ink, barriers


def force_runs(
    crop: np.ndarray, runs: int, *, budget: int = 1, levels=(80, 176), detail=True
) -> dict:
    """Find the fewest certain pixels forcing at least `runs` occupied runs.

    An occupied column has at least one ink pixel. Every binary completion
    with at most `budget` disagreements on disclosed pixels must meet the
    requested run count. Values <= levels[0] mean ink, >= levels[1] paper.
    A barrier costs the entire crop height in observations.

    With detail, a forced receipt includes [x, y] ink sites, whole paper
    columns and a lower bound witness for runs > 1. An insufficient receipt
    gives a counterexample even with every certain observation disclosed.
    Spans are zero-based half-open column ranges. See docs/research/runs.md.
    """
    if (
        not isinstance(crop, np.ndarray)
        or np.ma.isMaskedArray(crop)
        or crop.ndim != 2
        or crop.dtype != np.uint8
        or not 0 < crop.size <= 32768
    ):
        raise ValueError("Use a nonempty 8-bit grayscale rectangle of at most 32,768 pixels")
    if type(runs) is not int or runs < 1 or type(budget) is not int or budget < 0:
        raise ValueError("Use a positive integer run count and a nonnegative integer budget")
    if (
        not isinstance(levels, (tuple, list))
        or len(levels) != 2
        or any(type(v) is not int for v in levels)
        or not 0 <= levels[0] < levels[1] <= 255
        or type(detail) is not bool
    ):
        raise ValueError("Use ordered byte thresholds and a Boolean detail option")

    crop = np.asarray(crop)
    height, width = crop.shape
    dark = crop <= levels[0]
    paper = (crop >= levels[1]).all(axis=0)
    columns = (dark.sum(axis=0, dtype=np.int64) - paper).tolist()
    bound, need = runs - 1, budget + 1
    capacity, witness = _obstruction(columns, bound, need)

    raw = crop.tobytes()
    result = dict(
        schema=VERSION,
        size=[width, height],
        runs=runs,
        budget=budget,
        levels=list(levels),
        sha256=sha256(raw).hexdigest(),
        status="forced" if capacity is not None else "insufficient",
        observations=None,
        capacity=None,
        ink_count=None,
        paper_count=None,
    )
    if detail:
        result["source"] = b64encode(raw).decode("ascii")
    if capacity is None:
        if detail:
            result["counterexample"] = witness
        return result

    ink_count = need + bound * capacity
    paper_count = ink_count - capacity
    result.update(
        observations=ink_count + height * paper_count,
        capacity=capacity,
        ink_count=ink_count,
        paper_count=paper_count,
    )
    if detail:
        result["ink"], result["barriers"] = _disclose(
            dark, columns, capacity, ink_count, paper_count
        )
        if bound:
            result["lower_bound"] = witness
    return result
