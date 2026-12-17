"""Minimum number of original paper samples needed to force a fixed separation cost.

This small offline constructor uses successive shortest augmenting paths. The proof
is verified independently using only integer path prices and Dijkstra's algorithm.
"""

from __future__ import annotations

import argparse
import json
from base64 import b64decode, b64encode
from collections import defaultdict, deque
from pathlib import Path

from tools.check_opening import _grid, _scale, check

from .check_disclosure import verify

ROOT = Path(__file__).resolve().parent


def minimize(receipt, *, demand=None):
    check(receipt)
    k = receipt["k"] if demand is None else demand
    if type(k) is not int or not 0 < k <= receipt["k"]:
        raise ValueError("Requested bound outside the supplied opening proof")
    return _extract(receipt, k)


def _extract(receipt, k):
    x0, y0, x1, y1 = receipt["box"]
    w, h = x1 - x0, y1 - y0
    if w * h > 4096 or not 0 < k <= 128:
        raise ValueError("This offline constructor expects one small, positive example")
    n = w * h
    graph = [{} for _ in range(2 * n + 2)]
    start, end = 2 * n, 2 * n + 1

    def index(xy):
        return (xy[1] - y0) * w + xy[0] - x0

    def point(i):
        return [i % w + x0, i // w + y0]

    def edge(u, v, cap, cost):
        if v in graph[u]:
            raise ValueError("Duplicate edge")
        graph[u][v] = [cap, cost]
        graph[v][u] = [0, -cost]

    source = b64decode(receipt["source"])
    ink = _scale(source, receipt["dark"], receipt["paper"])
    lo, _ = receipt["thresholds"]
    seeds = set(map(index, receipt["seeds"]))
    if not all(ink[i] < lo for i in seeds):
        raise ValueError("This proof covers currently white seeds")
    valid = {i for i, v in enumerate(ink) if v < lo} - seeds
    adjacent, border = _grid(w, h)
    outside = set(border)
    first = {}
    for i in sorted(valid):
        u = 2 * i
        edge(u, u + 1, 1, 1)
        a = seeds.intersection(adjacent[i])
        if a:
            first[i] = min(a)
            edge(start, u, k + 1, 0)
        if i in outside:
            edge(u + 1, end, k + 1, 0)
        for j in adjacent[i]:
            if j in valid:
                edge(u + 1, 2 * j, k + 1, 0)

    def distances(origins):
        # Residual reverse arcs have negative costs. Every augmentation preserves
        # optimality, hence leaves no negative cycle.
        infinity = 10**12
        d = [infinity] * len(graph)
        back = [None] * len(graph)
        q = deque(origins)
        active = set(q)
        for s in q:
            d[s] = 0
        while q:
            u = q.popleft()
            active.remove(u)
            for v, (cap, cost) in graph[u].items():
                if cap > 0 and d[u] + cost < d[v]:
                    d[v] = d[u] + cost
                    back[v] = u
                    if v not in active:
                        q.append(v)
                        active.add(v)
        return d, back

    for _ in range(k):
        _, back = distances([start])
        v = end
        while v != start:
            u = back[v]
            if u is None:
                raise ValueError("Requested lower bound unavailable")
            graph[u][v][0] -= 1
            graph[v][u][0] += 1
            v = u
    # Potentials from a zero-cost super-source. Only a saturated unit arc
    # can require a positive surcharge to make every reduced cost nonnegative.
    d, _ = distances(range(len(graph)))
    surcharge = {
        i: d[2 * i + 1] - d[2 * i] - 1 for i in sorted(valid) if d[2 * i + 1] - d[2 * i] > 1
    }
    paths = []
    for v in graph[start]:
        if not graph[v][start][0]:
            continue
        path = [first[v // 2]]
        while v != end:
            path.append(v // 2)
            # Positive flow on original, zero-cost adjacency or terminal arcs.
            (v,) = [
                p for p, (cap, cost) in graph[v + 1].items() if cost == 0 and graph[p][v + 1][0]
            ]
        paths.append(path)
    disclosed = [i for p in paths for i in p[1:]]
    if len(disclosed) != len(set(disclosed)) or len(disclosed) != k * (d[end] - d[start]) - sum(
        surcharge.values()
    ):
        raise ValueError("Failed to extract a matching lower bound")
    return {
        "schema": "inkproof.disclosure/1",
        **{
            name: receipt[name]
            for name in (
                "box",
                "glyphs",
                "labels",
                "paper",
                "dark",
                "source_sha256",
                "thresholds",
                "seeds",
            )
        },
        "k": k,
        "paths": [[point(i) for i in p] for p in paths],
        "samples": b64encode(bytes(source[i] for i in disclosed)).decode("ascii"),
        "prices": [[*point(i), p] for i, p in surcharge.items()],
    }


def lower(paths, axis):
    # A repair must touch every path after its fixed white start.
    floor, i = max((min(p[axis] for p in path[1:]), j) for j, path in enumerate(paths))
    ceiling, j = min((max(p[axis] for p in path[1:]), j) for j, path in enumerate(paths))
    return max(1, floor - ceiling + 1), [j, i]


def strip(receipt):
    """Try one-pixel strips only, accepting simultaneous attainment of both lower bounds."""
    check(receipt)
    if not receipt["k"]:
        raise ValueError("No positive separator")
    x0, y0, x1, y1 = receipt["box"]
    paths = receipt["paths"]
    width, wx = lower(paths, 0)
    height, wy = lower(paths, 1)
    source = _scale(b64decode(receipt["source"]), receipt["dark"], receipt["paper"])
    free = {tuple(p) for p in receipt["seeds"]}

    def visible(x, y):
        return source[(y - y0) * (x1 - x0) + x - x0] <= receipt["source_max"]

    if min(width, height) != 1 or width * height < receipt["k"]:
        raise ValueError("No one-pixel strip at both lower bounds")
    for x in range(x0, x1 - width + 1):
        for y in range(y0, y1 - height + 1):
            rect = [(i, j) for j in range(y, y + height) for i in range(x, x + width)]
            if free.intersection(rect):
                continue
            block = [[i, j] for i, j in rect if visible(i, j)]
            if len(block) != receipt["k"]:
                continue
            if any(not any(p in block for p in route[1:]) for route in paths):
                continue
            updated = {**receipt, "cut": block}
            try:
                check(updated)
            except ValueError:
                continue
            return updated, dict(
                rectangle=[x, y, x + width, y + height],
                minimum_area=height * width,
                minimum_square_side=max(width, height),
                k=len(block),
                width_paths=wx,
                height_paths=wy,
            )
    raise ValueError("No simultaneous attainment found")


def distinct(opening, partial):
    """Check that requiring distinct origins costs exactly one extra nonseed pixel."""
    full = check(opening)
    info = verify(partial, opening=opening)
    if full["distinct_starts"] != full["k"]:
        raise ValueError("The upper witness reuses a seed")
    charge = info["shortest_price"]
    x0, y0, x1, y1 = opening["box"]
    seeds = {tuple(p) for p in opening["seeds"]}
    forced = defaultdict(list)
    # At equality all paths have the least price and every positive toll is
    # used. The distance to the nearest edge after a tolled vertex and the
    # vertex's own unit cost may already exhaust the whole path budget.
    for x, y, toll in partial["prices"]:
        edge_steps = min(x - x0, y - y0, x1 - 1 - x, y1 - 1 - y)
        if edge_steps + 1 + toll != charge:
            continue
        neighbors = seeds.intersection(((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
        if len(neighbors) == 1:
            forced[next(iter(neighbors))].append([x, y])
    witnesses = [
        dict(start=list(start), first_vertices=pts) for start, pts in forced.items() if len(pts) > 1
    ]
    if not witnesses:
        raise ValueError("The simple price obstruction is inconclusive")
    samples = sum(len(p) - 1 for p in opening["paths"])
    if samples != info["disclosed_samples"] + 1:
        raise ValueError("The two distinct-start bounds differ")
    return dict(nonseed_samples=samples, obstructions=witnesses)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--strip", type=Path, help="write a separate proof with the alternative optimal cut"
    )
    args = p.parse_args()
    opening = json.loads(Path("src/inkproof/demo/opening.json").read_bytes())
    comparison = json.loads(Path("examples/wells/comparison.json").read_bytes())
    audit = check(opening, comparison=comparison)
    disclosure = json.loads((ROOT / "disclosure.json").read_bytes())
    if minimize(opening) != disclosure:
        raise ValueError("Sparse reconstruction differs from the stored receipt")
    optimal = verify(disclosure, opening=opening)
    complete = distinct(opening, disclosure)
    repaired, bounds = strip(opening)
    check(repaired, comparison=comparison)
    if args.strip:
        with args.strip.open("x") as out:
            json.dump(repaired, out, separators=(",", ":"))
    samples = []
    for k in range(1, opening["k"] + 1):
        proof = _extract(opening, k)
        stats = verify(proof, crop=b64decode(opening["source"]))
        samples.append(stats["disclosed_samples"])
    print(
        json.dumps(
            dict(
                seeds=audit["seed_count"],
                cuts=[audit["k"], audit["shared_k"]],
                disclosed=optimal,
                distinct=complete,
                minimum_samples_by_demand=samples,
                strip={**bounds, "cut": repaired["cut"]},
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
