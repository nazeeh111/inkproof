"""Small disclosures preserving a specified aperture warning under all completions.

The paper cost is exact. Ink selection has a constructive upper bound and
a separate necessary bound. Claim optimality only when the bounds meet.
"""

from __future__ import annotations

from heapq import heappop, heappush, nsmallest
from itertools import chain

from .aperture import _buffer, _edge, aperture_test

VERSION = "inkproof.aperture-proof/1"


def _paper(rows, s, demand):
    """A maximal run of paper supports an interval of stripe starts."""
    count = len(rows[0]) - s + 1
    starts = [[] for _ in range(count)]
    for y, row in enumerate(rows):
        a = 0
        for x, value in enumerate(row + b"\1"):
            if value:
                if x - a >= s:
                    starts[a].append((s - x, y))
                a = x + 1
    heap, active, sites = [], {}, set()
    blocks = 0
    for x in range(count):
        for pair in starts[x]:
            heappush(heap, pair)
        active = {y: end for y, end in active.items() if end >= x}
        while len(active) < demand:
            if not heap:
                raise ValueError("Insufficient paper")
            neg_end, y = heappop(heap)
            if -neg_end >= x:
                active[y] = -neg_end
                blocks += 1
                sites.update((col, y) for col in range(x, s - neg_end))
    if len(sites) != count * demand + (s - 1) * blocks:
        raise RuntimeError("Invalid paper cover")
    return sites


def _caps(capacities, required, d):
    """All usable caps for a sum of the least costly rows."""
    valid = []
    for c in range(1, d + 1):
        if sum(min(z, c) for z in capacities) >= d + (required - 1) * c:
            valid.append(c)
    if not valid:
        raise ValueError("Insufficient row evidence")
    return valid


def _ink_bound(body, d, max_pairs, caps, target, repeats):
    # For cap c, obtain N >= A+2B-cV by charging occupied samples once
    # plus up to c extra credits in each available two-sided row.
    bounds = []
    for c in caps:
        total = d + (body - 1) * c
        bounds.append(
            max(
                total,
                2 * target,
                total + 2 * target - c * max_pairs,
                (total + c - 1) // c + target + repeats,
            )
        )
    return min(zip(bounds, caps, strict=True))


def _reserve(positions, r, g, d):
    """First try one site per row per half. Otherwise use the d nearest."""
    for distinct in (True, False):
        chosen = []
        for side, lines in enumerate(positions):
            candidates = (
                (x - r + 1 if side else r - x, y)
                for y, row in enumerate(lines)
                for x in (row[:1] if distinct else row)
            )
            chosen.append(nsmallest(d, candidates))
        a, b = chosen
        if len(a) == len(b) == d and all(
            left[0] + right[0] <= g + 1 for left, right in zip(a, reversed(b), strict=True)
        ):
            counts = [[0] * len(positions[0]) for _ in range(2)]
            for side, sites in enumerate(chosen):
                for _, y in sites:
                    counts[side][y] += 1
            return counts
    raise ValueError("Insufficient separator evidence")


def _trim(positions, counts, caps, p, d):
    """Release redundant sites after overlapping quotas have been filled."""
    left, right = counts
    a, b = caps
    total = (
        sum(min(x + y, a) for x, y in zip(left, right, strict=True)) - d - (p["body_rows"] - 1) * a
    )
    shared = (
        sum(min(x, y, b) for x, y in zip(left, right, strict=True)) - d - (p["shared_rows"] - 1) * b
    )
    r, g = p["radius"], p["gap_width"]

    def affected(x):
        return range(max(0, x - r + 1), min(g, x - r + g) + 1)

    slack = [-d] * (g + 1)
    for side, lines in enumerate(positions):
        for y, line in enumerate(lines):
            for x in line[: counts[side][y]]:
                for i in affected(x):
                    slack[i] += 1
    for side, lines in enumerate(positions):
        for y, line in enumerate(lines):
            for x in reversed(line[: counts[side][y]]):
                body_cost = int(left[y] + right[y] <= a)
                pair_cost = int(counts[side][y] <= min(counts[1 - side][y], b))
                if (
                    total < body_cost
                    or shared < pair_cost
                    or any(slack[i] == 0 for i in affected(x))
                ):
                    break
                total -= body_cost
                shared -= pair_cost
                counts[side][y] -= 1
                for i in affected(x):
                    slack[i] -= 1


def _ink(rows, policy, d):
    h = len(rows)
    r = policy["radius"]
    body, shared = policy["body_rows"], policy["shared_rows"]
    positions = [
        [[x for x in span if row[x] == 1] for row in rows]
        for span in (range(r - 1, -1, -1), range(r, 2 * r))
    ]
    capacity = [[len(row) for row in lines] for lines in positions]
    whole = [sum(t) for t in zip(*capacity, strict=True)]
    paired = [min(t) for t in zip(*capacity, strict=True)]
    caps = _caps(whole, body, d)
    b = _caps(paired, shared, d)[0]
    target = d + (shared - 1) * b
    g = policy["gap_width"]
    available = min(sum(1 in row[x : x + g] for row in rows) for x in (r - g, r))
    repeats = max(0, d - available)
    lower, a = _ink_bound(body, d, sum(bool(z) for z in paired), caps, target, repeats)
    counts = _reserve(positions, r, policy["gap_width"], d)
    left, right = counts

    # Grow paired rows first, breaking ties by the fewest extra sites.
    need = target - sum(min(left[y], right[y], b) for y in range(h))
    for j in range(1, b + 1):
        candidates = sorted(
            (int(left[y] < j) + int(right[y] < j), y)
            for y in range(h)
            if min(left[y], right[y]) < j <= paired[y]
        )
        for _, y in candidates:
            if need <= 0:
                break
            left[y] = max(j, left[y])
            right[y] = max(j, right[y])
            need -= 1
    need = d + (body - 1) * a - sum(min(left[y] + right[y], a) for y in range(h))
    for y in range(h):
        for side in range(2):
            if need <= 0:
                break
            n = min(max(0, a - left[y] - right[y]), capacity[side][y] - counts[side][y], need)
            counts[side][y] += n
            need -= n
    if sum(left) + sum(right) > lower:
        _trim(positions, counts, (a, b), policy, d)
    sites = {
        (x, y) for side in range(2) for y in range(h) for x in positions[side][y][: counts[side][y]]
    }
    if len(sites) < lower:
        raise RuntimeError("Inconsistent ink bound")
    return sites, lower


def _select(rows, policy, d):
    paper = _paper(rows, policy["stripe_width"], len(rows) - policy["stripe_rows"] + d)
    ink, bound = _ink(rows, policy, d)
    projected = [bytearray([2]) * len(row) for row in rows]
    for x, y in chain(ink, paper):
        projected[y][x] = rows[y][x]
    residual = _edge(projected, policy["radius"], policy)
    if residual["distance"] < d:
        raise RuntimeError("Disclosure failed its own challenge")
    return ink | paper, {"paper": len(paper), "ink": bound}, residual["costs"]


def disclose_aperture(gray, inner, side, *, width=None, levels=None, allowance=None):
    """Reveal enough samples to force one edge warning with cutoffs fixed.

    Returns a single-side disclosure. Samples are [x, y, gray] in the expanded
    context. The proof makes no assertion about disputed digits. Original
    pixels are needed to check provenance and the minimality claim.
    """
    if side not in ("left", "right"):
        raise ValueError("Choose left or right")
    pixels, w, h = _buffer(gray, width)
    base = aperture_test(pixels, inner, width=w, levels=levels, allowance=allowance)
    edge = base["edges"][side]
    if not edge or edge["distance"] <= base["allowance"]:
        raise ValueError("This side has no warning to preserve")
    low, high = base["levels"]
    x0, _, x1, _ = edge["band"]
    lut = bytes(1 if v <= low else 0 if v >= high else 2 for v in range(256))
    rows = [pixels[w * y + x0 : w * y + x1].translate(lut) for y in range(h)]
    sites, lower, costs = _select(rows, base["policy"], base["allowance"] + 1)
    samples = [[x + x0, y, pixels[w * y + x + x0]] for x, y in sorted(sites)]
    return {
        "schema": VERSION,
        "size": [w, h],
        "sha256": base["sha256"],
        "inner": base["inner"],
        "levels": base["levels"],
        "side": side,
        "allowance": base["allowance"],
        "samples": samples,
        "costs": costs,
        "lower": lower,
        "minimum_proved": len(samples) == sum(lower.values()),
    }
