"""Check a leading/1 receipt plus an independently computed arithmetic bound.

Run from the repository root with Python -B -S -m benchmarks.optimization.leading.verify.
No image library, InkProof import, flow computation or branch search is used.
"""

from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

from tools.check_leading import analyze, check, unique


def least_suffix(walls, quotas):
    """Least suffix counts satisfying lower quotas, by difference constraints."""
    w = len(walls)
    # c_i counts selected walls from i through the right edge. Each edge
    # (u,v,p) requires c_v >= c_u + p. c_W must be zero.
    graph = [[] for _ in range(w + 1)]
    maximum = [0] * (w + 1)
    for i in reversed(range(w)):
        maximum[i] = maximum[i + 1] + int(walls[i])
        graph[i + 1].append((i, 0))
        graph[i].append((i + 1, -int(walls[i])))
    for lft, right, need in quotas:  # right is exclusive
        graph[right].append((lft, need))
    counts = [0] * (w + 1)
    work = deque(range(w, -1, -1))
    while work:
        u = work.popleft()
        for v, delta in graph[u]:
            if counts[v] < counts[u] + delta:
                counts[v] = counts[u] + delta
                if counts[v] > maximum[v]:
                    return None
                work.append(v)
    return counts


def bound(d, h, w, ink, walls, missing, *, cases=None):
    """A guaranteed lower bound, given a feasible full raster."""
    needs = []
    anchors = {}
    for i in range(w):
        need = d - sum(ink[:i])
        if need <= 0:
            break
        anchors[need] = i
        common = -1
        for j in range(i, w):
            common &= missing[j]
            if common.bit_count() < need:
                needs.append((i, j + 1, need))
                break
    offers = []
    through = []
    for t in [*sorted(anchors, reverse=True), 0]:
        i = anchors.get(t, w)
        counts = least_suffix(walls, needs)
        if counts is None:
            break
        if not t or counts[i] < t:
            cost = tied = d
            for x in range(w):
                quota = max([t, *(q for j, q in through if x <= j)])
                # Same total: if fewer than q walls can precede x,
                # the q-th mandatory wall cannot precede it either.
                before = counts[0] - counts[x]
                tight = max([quota, *(q for _, q in through if before < q)])
                cost += h if counts[x] != counts[x + 1] else quota
                tied += h if counts[x] != counts[x + 1] else tight
            offers.append(min(cost + h - d, tied))
            if cases is not None:
                cases.append(
                    dict(
                        failing_start=i if t else None,
                        demand=t,
                        walls=[x for x in range(w) if counts[x] != counts[x + 1]],
                        base=cost,
                        same_count=tied,
                        surplus=cost + h - d,
                    )
                )
        if not t:
            break
        indices = [x for x in range(i, w) if walls[x]]
        if len(indices) < t:
            break
        through.append((indices[t - 1], t))
        needs.append((i, w, t))
    if not offers:
        raise ValueError("Infeasible source")
    return min(offers)


def verify(receipt, raw, *, explain=False):
    inspected = check(receipt, raw)
    if not inspected["forced"]:
        return inspected
    w, h = receipt["size"]
    _, ink, walls, rows = analyze(raw, w, receipt["body"], receipt["levels"])
    d = receipt["budget"] + 1
    cases = [] if explain else None
    price = bound(d, h, w, ink, walls, rows, cases=cases)
    if explain:
        inspected["wall_cases"] = cases
    size = inspected["observations"]
    if not receipt["lower_bound"] <= price <= size:
        raise ValueError("Conflicting bounds")
    return dict(inspected, arithmetic_bound=price, arithmetic_minimum_checked=price == size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path, help="Only the original-format receipt")
    p.add_argument("--crop", required=True, type=Path, help="Source grayscale bytes")
    p.add_argument(
        "--explain",
        action="store_true",
        help="Include the rank and surplus bounds for every feasible case",
    )
    args = p.parse_args()
    try:
        if args.receipt.stat().st_size >= 4_000_000 or args.crop.stat().st_size > 32768:
            raise ValueError("Input too large")
        receipt = json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
        print(
            json.dumps(
                verify(receipt, args.crop.read_bytes(), explain=args.explain), sort_keys=True
            )
        )
    except (ValueError, KeyError, OSError, TypeError, RecursionError) as exc:
        p.error(str(exc))
